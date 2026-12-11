//go:build windows

package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
)

func TestLoopbackLoginRequiresBrowserNavigationAndServesOnce(t *testing.T) {
	ticket := strings.Repeat("a", 43)
	targetServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/STASS/pair/ticket" || r.Header.Get("X-STASS-Launcher") != "1" {
			t.Error("invalid ticket request")
		}
		io.WriteString(w, `{"ticket":"`+ticket+`"}`)
	}))
	defer targetServer.Close()
	target, _ := url.Parse(targetServer.URL + "/STASS/")
	err := openPairedBrowser(target, workbenchSource{Code: "test-private-code"}, func(address string) error {
		for _, test := range []struct {
			site string
			want int
		}{{"cross-site", 403}, {"none", 200}, {"none", 410}} {
			req, _ := http.NewRequest("GET", address, nil)
			req.Header.Set("Sec-Fetch-Site", test.site)
			req.Header.Set("Sec-Fetch-Mode", "navigate")
			req.Header.Set("Sec-Fetch-Dest", "document")
			res, err := sourceClient().Do(req)
			if err != nil {
				return err
			}
			body, err := io.ReadAll(res.Body)
			res.Body.Close()
			if err != nil {
				return err
			}
			if res.StatusCode != test.want || strings.Contains(string(body), "test-private-code") ||
				strings.Contains(string(body), ticket) != (test.want == 200) {
				t.Fatalf("unexpected loopback response %d", res.StatusCode)
			}
		}
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
}
