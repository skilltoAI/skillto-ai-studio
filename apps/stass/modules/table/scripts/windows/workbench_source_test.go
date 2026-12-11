//go:build windows

package main

import (
	"net/http"
	"net/http/httptest"
	"net/url"
	"path/filepath"
	"testing"
)

func TestWorkbenchSourceAddress(t *testing.T) {
	for input, want := range map[string]string{
		"192.168.10.7":                  "http://192.168.10.7:8080/STASS/",
		"http://172.31.5.7:8081/STASS/": "http://172.31.5.7:8081/STASS/",
	} {
		got, err := sourceURL(input)
		if err != nil || got.String() != want {
			t.Fatalf("%q: %v, %v", input, got, err)
		}
	}
	for _, invalid := range []string{"", "127.0.0.1", "8.8.8.8", "https://10.0.0.5", "http://10.0.0.5:99999", "http://user:pass@10.0.0.5", "http://10.0.0.5/?code=test", "http://10.0.0.5/other"} {
		if _, err := sourceURL(invalid); err == nil {
			t.Errorf("accepted invalid address %q", invalid)
		}
	}
}

func TestWorkbenchSourcePersistsAndCanBeRemoved(t *testing.T) {
	path := filepath.Join(t.TempDir(), "installation.json")
	t.Cleanup(func() { _ = writeWorkbenchSource(path, workbenchSource{}) })
	want := workbenchSource{"http://192.168.10.7:8080/STASS/", "d2316753-8e48-43ab-8adf-265a1d914727", "fixture-code"}
	if err := writeWorkbenchSource(path, want); err != nil {
		t.Fatal(err)
	}
	got, err := loadWorkbenchSource(path)
	if err != nil || got != want {
		t.Fatalf("saved source could not be read: %v", err)
	}
	if err := writeWorkbenchSource(path, workbenchSource{}); err != nil {
		t.Fatal(err)
	}
	got, err = loadWorkbenchSource(path)
	if err != nil || got.URL != "" || got.Code != "" {
		t.Fatalf("saved source was not removed: %v", err)
	}
}

func TestWorkbenchSourceChecksHealthWithoutFollowingRedirect(t *testing.T) {
	const id = "d2316753-8e48-43ab-8adf-265a1d914727"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/redirect/health" {
			http.Redirect(w, r, "/STASS/health", http.StatusFound)
			return
		}
		if r.URL.Path != "/STASS/health" || r.Header.Get("Authorization") != "" {
			t.Errorf("unexpected health request: %s", r.URL.Path)
		}
		_, _ = w.Write([]byte(`{"service":"STASS","protocol":1,"instanceId":"` + id + `"}`))
	}))
	defer server.Close()
	target, _ := url.Parse(server.URL + "/STASS/")
	if got, err := identifiedWorkbench(target); err != nil || got.InstanceID != id {
		t.Fatalf("unexpected identity: %v, %v", got, err)
	}
	target.Path = "/redirect/"
	if _, err := identifiedWorkbench(target); err == nil {
		t.Fatal("accepted a redirected health response")
	}
}
