package acquisition

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/url"
	"os"
	"syscall"
	"time"
)

var (
	missing     = errors.New("artifact_missing")
	denied      = errors.New("distribution_denied")
	invalid     = errors.New("verification_failed")
	storage     = errors.New("private_storage_unavailable")
	interrupted = errors.New("transfer_interrupted")
)

type source interface {
	open(context.Context, string) (io.ReadCloser, error)
}

type local struct{ root *os.Root }

type limitedReader struct {
	ctx context.Context
	r   io.Reader
}

func (r limitedReader) Read(b []byte) (int, error) {
	if r.ctx.Err() != nil {
		return 0, interrupted
	}
	return r.r.Read(b)
}

func (l local) open(_ context.Context, name string) (io.ReadCloser, error) {
	info, e := l.root.Lstat(name)
	if os.IsNotExist(e) {
		return nil, missing
	}
	if e != nil || !info.Mode().IsRegular() {
		return nil, invalid
	}
	f, e := l.root.OpenFile(name, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if e != nil {
		return nil, invalid
	}
	st, e := f.Stat()
	if e != nil || !os.SameFile(info, st) {
		f.Close()
		return nil, invalid
	}
	return f, nil
}

// Only the launcher supplies the fixed release directory and redirect origins.
// The transport has no cookie jar, ambient proxy, credentials or compression.
type remote struct {
	base      string
	redirects map[string]bool
	transport *http.Transport
}

func (r remote) open(ctx context.Context, name string) (io.ReadCloser, error) {
	u, e := url.Parse(r.base)
	if r.transport == nil || r.transport.Proxy != nil || (r.transport.TLSClientConfig != nil && r.transport.TLSClientConfig.InsecureSkipVerify) || e != nil || u.Scheme != "https" || u.Host == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" {
		return nil, denied
	}
	req, e := http.NewRequestWithContext(ctx, "GET", u.JoinPath(name).String(), nil)
	if e != nil {
		return nil, denied
	}
	req.Header.Set("Accept-Encoding", "identity")
	client := http.Client{Transport: r.transport, Timeout: 10 * time.Minute, CheckRedirect: func(next *http.Request, via []*http.Request) error {
		if len(via) > 2 || next.URL.Scheme != "https" || next.URL.User != nil || !r.redirects[next.URL.Host] {
			return denied
		}
		next.Header.Del("Referer")
		return nil
	}}
	resp, e := client.Do(req)
	if e != nil {
		if errors.Is(e, denied) {
			return nil, denied
		}
		return nil, interrupted
	}
	if resp.StatusCode == http.StatusOK && resp.Header.Get("Content-Encoding") == "" {
		return resp.Body, nil
	}
	resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		return nil, missing
	}
	return nil, interrupted
}

func read(ctx context.Context, s source, name string, limit int64) ([]byte, error) {
	f, e := s.open(ctx, name)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	b, e := io.ReadAll(io.LimitReader(limitedReader{ctx, f}, limit+1))
	if e != nil {
		return nil, interrupted
	}
	if len(b) == 0 || int64(len(b)) > limit {
		return nil, invalid
	}
	return b, nil
}
