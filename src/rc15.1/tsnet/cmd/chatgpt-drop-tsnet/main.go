// ChatGPT Drop embedded Tailscale transport PoC.
//
// This helper embeds tailscale.com/tsnet and deliberately exposes only a
// loopback TCP proxy or a one-shot connectivity probe. It does not create a
// system VPN interface and does not require Tailscale.app or tailscaled.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"os/signal"
	"regexp"
	"runtime"
	"strings"
	"sync"
	"syscall"
	"time"

	"tailscale.com/ipn/ipnstate"
	"tailscale.com/tsnet"
)

const (
	defaultTarget       = "203.0.113.123:445"
	defaultListen       = "127.0.0.1:0"
	defaultLoginTimeout = 10 * time.Minute
	defaultDialTimeout  = 15 * time.Second
	defaultDialAttempts = 1
	defaultRetryDelay   = 2 * time.Second
)

var authURLRE = regexp.MustCompile(`https://login\.tailscale\.com/[^[:space:]]+`)

type userLogger struct {
	openOnce sync.Once
}

func sanitizeURL(s string) string {
	return authURLRE.ReplaceAllString(s, "[AUTH_URL_REDACTED]")
}

func trimURL(s string) string {
	return strings.TrimRight(s, `\"'.,;:!?)]}>`)
}

func openBrowser(url string) error {
	switch runtime.GOOS {
	case "darwin":
		return exec.Command("/usr/bin/open", url).Start()
	case "windows":
		return exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
	default:
		return exec.Command("xdg-open", url).Start()
	}
}

func (l *userLogger) Logf(format string, args ...any) {
	msg := fmt.Sprintf(format, args...)
	if raw := authURLRE.FindString(msg); raw != "" {
		url := trimURL(raw)
		l.openOnce.Do(func() {
			fmt.Println("TSNET_AUTH_REQUIRED=YES")
			if err := openBrowser(url); err != nil {
				fmt.Printf("TSNET_AUTH_BROWSER_OPEN=FAIL:%T:%v\n", err, err)
				fmt.Println("TSNET_AUTH_URL_REDACTED=YES")
				fmt.Println("TSNET_AUTH_ACTION=Open the login URL shown locally by Tailscale without pasting it into chat")
				return
			}
			fmt.Println("TSNET_AUTH_BROWSER_OPEN=PASS")
			fmt.Println("TSNET_AUTH_URL_REDACTED=YES")
		})
	}
	fmt.Printf("TSNET_USER_LOG=%s\n", sanitizeURL(strings.TrimSpace(msg)))
}

func targetHost(target string) string {
	host, _, err := net.SplitHostPort(target)
	if err == nil {
		return strings.Trim(host, "[]")
	}
	return strings.Trim(target, "[]")
}

func peerMatchesTarget(peer *ipnstate.PeerStatus, host string) bool {
	for _, ip := range peer.TailscaleIPs {
		if ip.String() == host {
			return true
		}
	}
	firstLabel := func(name string) string {
		name = strings.TrimSuffix(strings.ToLower(strings.TrimSpace(name)), ".")
		if i := strings.IndexByte(name, '.'); i >= 0 {
			name = name[:i]
		}
		return name
	}
	want := firstLabel(host)
	return want != "" && (firstLabel(peer.HostName) == want || firstLabel(peer.DNSName) == want)
}

func printTargetPeerStatus(status *ipnstate.Status, target string) {
	if status == nil {
		fmt.Println("TSNET_STATUS_AVAILABLE=NO")
		return
	}
	fmt.Println("TSNET_STATUS_AVAILABLE=YES")
	fmt.Printf("TSNET_BACKEND_STATE=%s\n", status.BackendState)
	fmt.Printf("TSNET_SELF_IP_COUNT=%d\n", len(status.TailscaleIPs))

	host := targetHost(target)
	for _, peer := range status.Peer {
		if peer == nil || !peerMatchesTarget(peer, host) {
			continue
		}
		fmt.Println("TSNET_TARGET_PEER_VISIBLE=YES")
		fmt.Printf("TSNET_TARGET_PEER_HOSTNAME=%s\n", peer.HostName)
		fmt.Printf("TSNET_TARGET_PEER_ONLINE=%t\n", peer.Online)
		fmt.Printf("TSNET_TARGET_PEER_IN_NETWORK_MAP=%t\n", peer.InNetworkMap)
		fmt.Printf("TSNET_TARGET_PEER_IN_MAGICKSOCK=%t\n", peer.InMagicSock)
		fmt.Printf("TSNET_TARGET_PEER_IN_ENGINE=%t\n", peer.InEngine)
		fmt.Printf("TSNET_TARGET_PEER_RELAY=%s\n", peer.Relay)
		if peer.LastHandshake.IsZero() {
			fmt.Println("TSNET_TARGET_PEER_LAST_HANDSHAKE=NONE")
		} else {
			fmt.Printf("TSNET_TARGET_PEER_LAST_HANDSHAKE=%s\n", peer.LastHandshake.UTC().Format(time.RFC3339))
		}
		return
	}
	fmt.Println("TSNET_TARGET_PEER_VISIBLE=NO")
}

func dialTarget(ctx context.Context, srv *tsnet.Server, target string, timeout time.Duration) (net.Conn, error) {
	dialCtx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	return srv.Dial(dialCtx, "tcp", target)
}

func dialTargetWithRetry(ctx context.Context, srv *tsnet.Server, target string, timeout time.Duration, attempts int, retryDelay time.Duration) (net.Conn, error) {
	if attempts < 1 {
		attempts = 1
	}
	var lastErr error
	for attempt := 1; attempt <= attempts; attempt++ {
		fmt.Printf("TSNET_TARGET_TCP_ATTEMPT=%d/%d\n", attempt, attempts)
		conn, err := dialTarget(ctx, srv, target, timeout)
		if err == nil {
			fmt.Printf("TSNET_TARGET_TCP_ATTEMPT_RESULT=%d:PASS\n", attempt)
			return conn, nil
		}
		lastErr = err
		fmt.Printf("TSNET_TARGET_TCP_ATTEMPT_RESULT=%d:FAIL:%T:%v\n", attempt, err, err)
		if attempt == attempts {
			break
		}
		timer := time.NewTimer(retryDelay)
		select {
		case <-ctx.Done():
			timer.Stop()
			return nil, ctx.Err()
		case <-timer.C:
		}
	}
	return nil, lastErr
}

func runProbe(ctx context.Context, srv *tsnet.Server, target string, timeout time.Duration, attempts int, retryDelay time.Duration) error {
	conn, err := dialTargetWithRetry(ctx, srv, target, timeout, attempts, retryDelay)
	if err != nil {
		return err
	}
	defer conn.Close()
	fmt.Println("TSNET_TARGET_TCP=PASS")
	return nil
}

func proxyOne(ctx context.Context, srv *tsnet.Server, local net.Conn, target string, timeout time.Duration, attempts int, retryDelay time.Duration) {
	defer local.Close()

	remote, err := dialTargetWithRetry(ctx, srv, target, timeout, attempts, retryDelay)
	if err != nil {
		fmt.Printf("TSNET_PROXY_DIAL=FAIL:%T:%v\n", err, err)
		return
	}
	defer remote.Close()

	done := make(chan struct{}, 2)
	var closeOnce sync.Once
	closeBoth := func() {
		_ = local.Close()
		_ = remote.Close()
	}
	copyOne := func(dst, src net.Conn) {
		_, _ = io.Copy(dst, src)
		if cw, ok := dst.(interface{ CloseWrite() error }); ok {
			_ = cw.CloseWrite()
		}
		done <- struct{}{}
	}

	go copyOne(remote, local)
	go copyOne(local, remote)

	select {
	case <-ctx.Done():
		closeOnce.Do(closeBoth)
	case <-done:
		closeOnce.Do(closeBoth)
	}

	select {
	case <-done:
	case <-time.After(2 * time.Second):
	}
}

func runProxy(ctx context.Context, srv *tsnet.Server, target, listen string, timeout time.Duration, attempts int, retryDelay time.Duration) error {
	if err := runProbe(ctx, srv, target, timeout, attempts, retryDelay); err != nil {
		return fmt.Errorf("target preflight: %w", err)
	}

	ln, err := net.Listen("tcp", listen)
	if err != nil {
		return fmt.Errorf("loopback listen: %w", err)
	}
	defer ln.Close()

	host, _, err := net.SplitHostPort(ln.Addr().String())
	if err != nil || (host != "127.0.0.1" && host != "::1") {
		return fmt.Errorf("refusing non-loopback listener %q", ln.Addr().String())
	}

	fmt.Printf("TSNET_PROXY_READY=%s\n", ln.Addr().String())

	go func() {
		<-ctx.Done()
		_ = ln.Close()
	}()

	for {
		conn, err := ln.Accept()
		if err != nil {
			if ctx.Err() != nil || errors.Is(err, net.ErrClosed) {
				return nil
			}
			return fmt.Errorf("loopback accept: %w", err)
		}
		go proxyOne(ctx, srv, conn, target, timeout, attempts, retryDelay)
	}
}

func main() {
	var (
		mode         = flag.String("mode", "probe", "probe or proxy")
		stateDir     = flag.String("state-dir", "", "persistent tsnet state directory (required)")
		hostname     = flag.String("hostname", "", "collision-safe tailnet hostname (required)")
		target       = flag.String("target", defaultTarget, "tailnet TCP target host:port")
		listen       = flag.String("listen", defaultListen, "loopback listener for proxy mode")
		loginTimeout = flag.Duration("login-timeout", defaultLoginTimeout, "maximum first-login/startup wait")
		dialTimeout  = flag.Duration("dial-timeout", defaultDialTimeout, "per-attempt target dial timeout")
		dialAttempts = flag.Int("dial-attempts", defaultDialAttempts, "bounded target dial attempts in the same tsnet process")
		retryDelay   = flag.Duration("dial-retry-delay", defaultRetryDelay, "delay between target dial attempts")
	)
	flag.Parse()

	if *stateDir == "" {
		fmt.Fprintln(os.Stderr, "TSNET_ERROR=STATE_DIR_REQUIRED")
		os.Exit(64)
	}
	if *hostname == "" {
		fmt.Fprintln(os.Stderr, "TSNET_ERROR=HOSTNAME_REQUIRED")
		os.Exit(64)
	}
	if *mode != "probe" && *mode != "proxy" {
		fmt.Fprintln(os.Stderr, "TSNET_ERROR=MODE_MUST_BE_PROBE_OR_PROXY")
		os.Exit(64)
	}
	if *dialAttempts < 1 || *dialAttempts > 20 {
		fmt.Fprintln(os.Stderr, "TSNET_ERROR=DIAL_ATTEMPTS_RANGE_1_TO_20")
		os.Exit(64)
	}
	if *retryDelay < 0 {
		fmt.Fprintln(os.Stderr, "TSNET_ERROR=DIAL_RETRY_DELAY_NEGATIVE")
		os.Exit(64)
	}

	if err := os.MkdirAll(*stateDir, 0700); err != nil {
		fmt.Fprintf(os.Stderr, "TSNET_ERROR=STATE_DIR_CREATE:%T:%v\n", err, err)
		os.Exit(73)
	}
	_ = os.Chmod(*stateDir, 0700)

	fmt.Printf("TSNET_MODE=%s\n", *mode)
	fmt.Printf("TSNET_STATE_DIR=%s\n", *stateDir)
	fmt.Printf("TSNET_HOSTNAME=%s\n", *hostname)
	fmt.Printf("TSNET_TARGET=%s\n", *target)
	fmt.Printf("TSNET_DIAL_ATTEMPTS=%d\n", *dialAttempts)
	fmt.Printf("TSNET_DIAL_TIMEOUT=%s\n", dialTimeout.String())
	fmt.Printf("TSNET_DIAL_RETRY_DELAY=%s\n", retryDelay.String())
	fmt.Println("TSNET_EXTERNAL_TAILSCALE_APP_REQUIRED=NO")

	logger := &userLogger{}
	srv := &tsnet.Server{
		Dir:      *stateDir,
		Hostname: *hostname,
		UserLogf: logger.Logf,
	}
	defer srv.Close()

	rootCtx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	upCtx, cancelUp := context.WithTimeout(rootCtx, *loginTimeout)
	status, err := srv.Up(upCtx)
	cancelUp()
	if err != nil {
		fmt.Fprintf(os.Stderr, "TSNET_UP=FAIL:%T:%v\n", err, err)
		os.Exit(69)
	}
	fmt.Println("TSNET_UP=PASS")
	printTargetPeerStatus(status, *target)

	switch *mode {
	case "probe":
		if err := runProbe(rootCtx, srv, *target, *dialTimeout, *dialAttempts, *retryDelay); err != nil {
			fmt.Fprintf(os.Stderr, "TSNET_TARGET_TCP=FAIL:%T:%v\n", err, err)
			os.Exit(68)
		}
	case "proxy":
		if err := runProxy(rootCtx, srv, *target, *listen, *dialTimeout, *dialAttempts, *retryDelay); err != nil {
			fmt.Fprintf(os.Stderr, "TSNET_PROXY=FAIL:%T:%v\n", err, err)
			os.Exit(68)
		}
	}
}
