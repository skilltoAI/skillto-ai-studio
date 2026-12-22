//go:build windows

package main

import (
	"bytes"
	"crypto/rand"
	"encoding/binary"
	"encoding/json"
	"errors"
	"html/template"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"sync/atomic"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

var loginForm = template.Must(template.New("login").Parse(`<!doctype html><meta charset="utf-8">
<title>正在打开局域网工作台</title><form method="post" action="{{.Action}}">
<input type="hidden" name="ticket" value="{{.Ticket}}"><button>进入工作台</button></form>
<script nonce="{{.Nonce}}">document.forms[0].submit()</script>`))

// The loopback port is visible to other accounts on a shared Windows PC.
// Check the Windows user owning the browser's client socket before serving the form.
var tcpTable = windows.NewLazySystemDLL("iphlpapi.dll").NewProc("GetExtendedTcpTable")

func sameUserBrowser(peer, listener netip.AddrPort) bool {
	if !peer.Addr().IsLoopback() || !listener.Addr().IsLoopback() {
		return false
	}
	var size uint32
	var table []byte
	for attempt := 0; attempt < 4; attempt++ {
		var buffer uintptr
		if len(table) > 0 {
			buffer = uintptr(unsafe.Pointer(&table[0]))
		}
		// TCP_TABLE_OWNER_PID_CONNECTIONS, IPv4, MIB_TCPTABLE_OWNER_PID.
		status, _, _ := tcpTable.Call(buffer, uintptr(unsafe.Pointer(&size)), 0, windows.AF_INET, 4, 0)
		if status == uintptr(windows.ERROR_INSUFFICIENT_BUFFER) {
			table = make([]byte, size)
			continue
		}
		if status != 0 || len(table) < 4 {
			return false
		}
		count := int(binary.LittleEndian.Uint32(table))
		for i := 0; i < count && 4+(i+1)*24 <= len(table); i++ {
			row := table[4+i*24:]
			if netip.AddrFrom4([4]byte(row[4:8])) == peer.Addr() && binary.BigEndian.Uint16(row[8:]) == peer.Port() &&
				netip.AddrFrom4([4]byte(row[12:16])) == listener.Addr() && binary.BigEndian.Uint16(row[16:]) == listener.Port() {
				return processOwnedByUser(binary.LittleEndian.Uint32(row[20:]))
			}
		}
		return false
	}
	return false
}

func processOwnedByUser(pid uint32) bool {
	process, err := windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
	if err != nil {
		return false
	}
	defer windows.CloseHandle(process)
	var token windows.Token
	if windows.OpenProcessToken(process, windows.TOKEN_QUERY, &token) != nil {
		return false
	}
	defer token.Close()
	other, err := token.GetTokenUser()
	if err != nil {
		return false
	}
	user, err := windows.GetCurrentProcessToken().GetTokenUser()
	return err == nil && user.User.Sid.Equals(other.User.Sid)
}

func requestLoginTicket(target *url.URL, source workbenchSource, bridge string) (string, error) {
	data, err := json.Marshal(map[string]string{"instanceId": source.InstanceID, "code": source.Code, "bridge": bridge})
	if err != nil {
		return "", err
	}
	req, err := http.NewRequest(http.MethodPost, target.JoinPath("pair/ticket").String(), bytes.NewReader(data))
	if err != nil {
		return "", err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-STASS-Launcher", "1")
	resp, err := sourceClient().Do(req)
	if err != nil {
		return "", errors.New("无法连接局域网工作台，请检查网络后重试")
	}
	defer resp.Body.Close()
	var result struct {
		Ticket string
		Error  string
	}
	if json.NewDecoder(io.LimitReader(resp.Body, 4096)).Decode(&result) != nil {
		return "", errors.New("工作台登录响应无效")
	}
	if resp.StatusCode != http.StatusOK {
		if result.Error != "" {
			return "", errors.New(result.Error)
		}
		return "", errors.New("工作台拒绝了自动登录请求")
	}
	if len(result.Ticket) != 43 {
		return "", errors.New("工作台登录票据无效")
	}
	return result.Ticket, nil
}

func openPairedBrowser(target *url.URL, source workbenchSource, open func(string) error) error {
	return pairedBrowser(target, source, open, false)
}

func pairedBrowser(target *url.URL, source workbenchSource, open func(string) error, mapped bool) error {
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return err
	}
	addr := listener.Addr().(*net.TCPAddr).AddrPort()
	bridge := "http://" + addr.String()
	ticket, err := requestLoginTicket(target, source, bridge)
	if err != nil {
		listener.Close()
		return err
	}
	if mapped {
		// The connection remains local, but browser cookies must be isolated per remote server.
		browser := *target
		browser.Host = net.JoinHostPort("stass-"+source.InstanceID+".localhost", target.Port())
		target = &browser
	}
	nonce := rand.Text()
	var served atomic.Bool
	server := &http.Server{ReadHeaderTimeout: 3 * time.Second, WriteTimeout: 5 * time.Second, MaxHeaderBytes: 8192}
	server.Handler = http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		peer, err := netip.ParseAddrPort(r.RemoteAddr)
		if err != nil || r.Host != addr.String() || r.Method != http.MethodGet || r.RequestURI != "/" ||
			r.Header.Get("Sec-Fetch-Site") != "none" || r.Header.Get("Sec-Fetch-Mode") != "navigate" ||
			r.Header.Get("Sec-Fetch-Dest") != "document" || !sameUserBrowser(peer, addr) {
			http.Error(w, "Forbidden", http.StatusForbidden)
			return
		}
		if !served.CompareAndSwap(false, true) {
			http.Error(w, "Expired", http.StatusGone)
			return
		}
		w.Header().Set("Connection", "close")
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Referrer-Policy", "origin")
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Header().Set("Content-Security-Policy", "default-src 'none'; script-src 'nonce-"+nonce+"'; form-action "+target.Scheme+"://"+target.Host+"; frame-ancestors 'none'; base-uri 'none'")
		loginForm.Execute(w, struct{ Action, Ticket, Nonce string }{target.JoinPath("pair/bridge").String(), ticket, nonce})
	})
	go server.Serve(listener)
	timer := time.AfterFunc(time.Minute, func() { server.Close() })
	if err := open(bridge + "/"); err != nil {
		timer.Stop()
		server.Close()
		return err
	}
	return nil
}
