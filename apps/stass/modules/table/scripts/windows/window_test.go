//go:build windows

package main

import (
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestReadConfigExplainsMissingInstallationAndCustomRoot(t *testing.T) {
	path := filepath.Join(t.TempDir(), "config", "installation.json")
	_, _, err := readConfig(path)
	if !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("expected a missing file error, got %v", err)
	}
	for _, hint := range []string{"Setup.exe", "开始菜单", "--config", path} {
		if !strings.Contains(err.Error(), hint) {
			t.Errorf("missing %q in error: %v", hint, err)
		}
	}

	if err := os.MkdirAll(path, 0700); err != nil {
		t.Fatal(err)
	}
	_, _, err = readConfig(path)
	if err == nil || !strings.Contains(err.Error(), "无法读取") || strings.Contains(err.Error(), "Setup.exe") {
		t.Fatalf("expected a read error without first-install guidance, got %v", err)
	}
}

func TestWorkbenchLANURLUsesActiveAddressAndConfiguredPort(t *testing.T) {
	for address, expected := range map[string]string{
		"192.168.3.55": "http://192.168.3.55:8091/STASS/", "": "", "0.0.0.0": "", "127.0.0.1": "",
	} {
		if actual := lanURL("http://127.0.0.1:8091/STASS/", address); actual != expected {
			t.Fatalf("address %q produced %q, want %q", address, actual, expected)
		}
	}
}

func TestVerifyBeamDistinguishesLegacyRelease(t *testing.T) {
	root := t.TempDir()
	manifest := []byte(`{"files":{"program/service.py":"irrelevant"}}`)
	if err := os.WriteFile(filepath.Join(root, "release.json"), manifest, 0600); err != nil {
		t.Fatal(err)
	}
	if err := verifyBeam(root, fmt.Sprintf("%x", sha256.Sum256(manifest))); !errors.Is(err, errBeamNotIncluded) {
		t.Fatalf("legacy release should report that Beam is absent: %v", err)
	}
}

func TestVerifyBeamRejectsTamperedOrUnlistedRuntime(t *testing.T) {
	root := t.TempDir()
	dir := filepath.Join(root, "beam")
	if err := os.Mkdir(dir, 0700); err != nil {
		t.Fatal(err)
	}
	exe := filepath.Join(dir, "SkilltoBeam.exe")
	original := []byte("original payload")
	if err := os.WriteFile(exe, original, 0600); err != nil {
		t.Fatal(err)
	}
	manifest, err := json.Marshal(map[string]any{"files": map[string]string{
		"beam/SkilltoBeam.exe": fmt.Sprintf("%x", sha256.Sum256(original)),
	}})
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "release.json"), manifest, 0600); err != nil {
		t.Fatal(err)
	}
	digest := fmt.Sprintf("%x", sha256.Sum256(manifest))
	if err := verifyBeam(root, digest); err != nil {
		t.Fatal(err)
	}
	if err := verifyBeam(root, "wrong"); err == nil {
		t.Fatal("wrong manifest digest was accepted")
	}
	extra := filepath.Join(dir, "unlisted.dll")
	if err := os.WriteFile(extra, []byte("extra"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := verifyBeam(root, digest); err == nil {
		t.Fatal("unlisted DLL was accepted")
	}
	if err := os.Remove(extra); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(exe, []byte("changed payload"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := verifyBeam(root, digest); err == nil {
		t.Fatal("tampered EXE was accepted")
	}
}
