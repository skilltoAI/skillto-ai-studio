//go:build windows

package main

import (
	"context"
	"encoding/json"
	"errors"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"
)

var targetLock sync.Mutex

// The helper owns the encrypted catalog. Never expose the selected remote code to WebView.
func (a *Launcher) Workspace(request string) (string, error) {
	var args map[string]any
	if len(request) > 4096 || json.Unmarshal([]byte(request), &args) != nil || args == nil {
		return "", errors.New("无效请求")
	}
	timeout := 20 * time.Second
	if args["action"] == "codex-check" || args["action"] == "codex-connect" {
		timeout = 55 * time.Second
	} else {
		targetLock.Lock()
		defer targetLock.Unlock()
	}
	c, _, err := readConfig(a.cfg.ConfigFile)
	if err != nil {
		return "", err
	}
	old, err := loadWorkbenchSource(c.ConfigFile)
	if err != nil {
		return "", err
	}
	args["legacy"] = old
	args["base"] = c.URL
	args["instance"] = c.InstanceID
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := exec.CommandContext(ctx, c.PythonExecutable, "-B", "-X", "utf8", filepath.Join(c.Program.Directory, "workspace_targets.py"), filepath.Dir(c.ConfigFile))
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	data, _ := json.Marshal(args)
	cmd.Stdin = strings.NewReader(string(data))
	out, err := cmd.Output()
	if err != nil {
		return "", errors.New("工作台连接失败，请检查服务或配对码")
	}
	var result struct {
		Error string
		Login workbenchSource
	}
	if json.Unmarshal(out, &result) != nil {
		return "", errors.New("工作台响应无效")
	}
	if result.Error != "" {
		return "", errors.New(result.Error)
	}
	if args["action"] == "open" {
		source := result.Login
		u, err := sourceURL(source.URL)
		if err != nil {
			return "", err
		}
		if u.Hostname() == "127.0.0.1" && source.Code == "" {
			return "{}", openBrowser(u.String())
		}
		if u.Hostname() == "127.0.0.1" {
			var mapped struct {
				Login struct{ SNV json.RawMessage }
			}
			if json.Unmarshal(out, &mapped) != nil || len(mapped.Login.SNV) == 0 {
				return "{}", openBrowser(u.String())
			}
			return "{}", pairedBrowser(u, source, openBrowser, true)
		}
		return "{}", openPairedBrowser(u, source, openBrowser)
	}
	return string(out), nil
}
