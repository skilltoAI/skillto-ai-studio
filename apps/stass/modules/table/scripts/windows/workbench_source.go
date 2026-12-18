//go:build windows

package main

import (
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/netip"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	"unsafe"

	"github.com/google/uuid"
	ui "github.com/wailsapp/wails/v2/pkg/runtime"
	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

const sourceRegistry = `Software\Skillto.ai\Studio\WorkbenchSources`

type workbenchSource struct {
	URL        string `json:"url"`
	InstanceID string `json:"instanceId"`
	Code       string `json:"code"`
}

type workbenchSourceView struct {
	URL     string `json:"url"`
	HasCode bool   `json:"hasCode"`
}

func sourceValueName(configFile string) string {
	return fmt.Sprintf("%x", sha256.Sum256([]byte(strings.ToLower(filepath.Clean(configFile)))))
}

func sourceURL(raw string) (*url.URL, error) {
	raw = strings.TrimSpace(raw)
	if !strings.Contains(raw, "://") {
		raw = "http://" + raw
	}
	parsed, err := url.Parse(raw)
	if err == nil && parsed.Scheme == "http" && parsed.User == nil && parsed.RawQuery == "" &&
		!parsed.ForceQuery && parsed.Fragment == "" && parsed.RawPath == "" &&
		(parsed.Path == "" || parsed.Path == "/" || parsed.Path == "/STASS" || parsed.Path == "/STASS/") {
		address, addressErr := netip.ParseAddr(parsed.Hostname())
		port := parsed.Port()
		if port == "" {
			port = "8080"
		}
		number, portErr := strconv.Atoi(port)
		if addressErr == nil && address.Is4() && (address.IsPrivate() || (address.String() == "127.0.0.1" && parsed.Port() != "")) && portErr == nil && number > 0 && number <= 65535 {
			return &url.URL{Scheme: "http", Host: address.String() + ":" + strconv.Itoa(number), Path: "/STASS/"}, nil
		}
	}
	return nil, errors.New("请输入局域网 IPv4 地址和端口，例如 192.168.1.20:8080")
}

func protectSource(data []byte, encrypt bool) ([]byte, error) {
	input := windows.DataBlob{Size: uint32(len(data)), Data: &data[0]}
	var output windows.DataBlob
	var err error
	if encrypt {
		err = windows.CryptProtectData(&input, nil, nil, 0, nil, windows.CRYPTPROTECT_UI_FORBIDDEN, &output)
	} else {
		err = windows.CryptUnprotectData(&input, nil, nil, 0, nil, windows.CRYPTPROTECT_UI_FORBIDDEN, &output)
	}
	if err != nil {
		return nil, errors.New("无法读取或保护当前 Windows 用户的工作台来源")
	}
	defer windows.LocalFree(windows.Handle(unsafe.Pointer(output.Data)))
	return append([]byte(nil), unsafe.Slice(output.Data, output.Size)...), nil
}

func loadWorkbenchSource(configFile string) (workbenchSource, error) {
	var source workbenchSource
	key, err := registry.OpenKey(registry.CURRENT_USER, sourceRegistry, registry.QUERY_VALUE)
	if errors.Is(err, os.ErrNotExist) {
		return source, nil
	}
	if err != nil {
		return source, err
	}
	defer key.Close()
	sealed, _, err := key.GetBinaryValue(sourceValueName(configFile))
	if errors.Is(err, os.ErrNotExist) {
		return source, nil
	}
	if err != nil {
		return source, err
	}
	if len(sealed) == 0 {
		return source, errors.New("本机保存的工作台来源为空")
	}
	data, err := protectSource(sealed, false)
	if err != nil {
		return source, err
	}
	return source, json.Unmarshal(data, &source)
}

func writeWorkbenchSource(configFile string, source workbenchSource) error {
	key, _, err := registry.CreateKey(registry.CURRENT_USER, sourceRegistry, registry.SET_VALUE)
	if err != nil {
		return err
	}
	defer key.Close()
	name := sourceValueName(configFile)
	if source.URL == "" {
		err = key.DeleteValue(name)
		if errors.Is(err, os.ErrNotExist) {
			return nil
		}
		return err
	}
	data, err := json.Marshal(source)
	if err != nil {
		return err
	}
	sealed, err := protectSource(data, true)
	if err != nil {
		return err
	}
	return key.SetBinaryValue(name, sealed)
}

func sourceClient() *http.Client {
	return &http.Client{
		Timeout:       4 * time.Second,
		Transport:     &http.Transport{DisableKeepAlives: true},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
}

type workbenchIdentity struct {
	Service          string
	Protocol         int
	InstanceID       string
	LANBrowserLogin  int
	WorkspaceSharing int
}

func identifiedWorkbench(target *url.URL) (workbenchIdentity, error) {
	var identity workbenchIdentity
	response, err := sourceClient().Get(target.JoinPath("health").String())
	if err != nil {
		return identity, errors.New("局域网工作台不可达，请检查目标地址和网络")
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK || json.NewDecoder(io.LimitReader(response.Body, 65536)).Decode(&identity) != nil ||
		identity.Service != "STASS" || identity.Protocol != 1 || uuid.Validate(identity.InstanceID) != nil {
		return identity, errors.New("此地址未返回受支持的 Studio 工作台身份")
	}
	return identity, nil
}

func (a *Launcher) WorkbenchSource() (workbenchSourceView, error) {
	source, err := loadWorkbenchSource(a.cfg.ConfigFile)
	return workbenchSourceView{URL: source.URL, HasCode: source.Code != ""}, err
}

func (a *Launcher) SaveWorkbenchSource(address, code string) error {
	target, err := sourceURL(address)
	if err != nil {
		return err
	}
	code = strings.TrimSpace(code)
	if len(code) > 128 || strings.ContainsAny(code, " \t\r\n") {
		return errors.New("配对码格式不正确")
	}
	identity, err := identifiedWorkbench(target)
	if err != nil {
		return err
	}
	if code == "" {
		previous, err := loadWorkbenchSource(a.cfg.ConfigFile)
		if err != nil {
			return err
		}
		if previous.URL == target.String() && previous.InstanceID == identity.InstanceID {
			code = previous.Code
		}
	}
	return writeWorkbenchSource(a.cfg.ConfigFile, workbenchSource{target.String(), identity.InstanceID, code})
}

func (a *Launcher) ForgetWorkbenchSource() error {
	return writeWorkbenchSource(a.cfg.ConfigFile, workbenchSource{})
}

func (a *Launcher) OpenLANWorkbench() error {
	source, err := loadWorkbenchSource(a.cfg.ConfigFile)
	if err != nil {
		return err
	}
	target, err := sourceURL(source.URL)
	if err != nil {
		return errors.New("请先保存局域网工作台地址")
	}
	identity, err := identifiedWorkbench(target)
	if err != nil {
		return err
	}
	if identity.InstanceID != source.InstanceID {
		return errors.New("目标工作台身份已变化，请核对地址并重新保存")
	}
	if source.Code != "" && identity.LANBrowserLogin == 1 {
		return openPairedBrowser(target, source, openBrowser)
	}
	return openBrowser(target.String())
}

func (a *Launcher) CopySavedPairCode() error {
	source, err := loadWorkbenchSource(a.cfg.ConfigFile)
	if err != nil {
		return err
	}
	if source.Code == "" {
		return errors.New("此连接没有保存配对码")
	}
	return ui.ClipboardSetText(a.ctx, source.Code)
}
