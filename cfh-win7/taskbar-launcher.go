// Windows 7 per-user taskbar launcher for a movable CFH distribution.
package main

import (
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

func validLauncher(path string) bool {
	if !filepath.IsAbs(path) || !strings.EqualFold(filepath.Base(path), "CFH.exe") {
		return false
	}
	for _, name := range []string{path, filepath.Join(filepath.Dir(path), "data", "start.ps1")} {
		info, err := os.Stat(name)
		if err != nil || !info.Mode().IsRegular() {
			return false
		}
	}
	return true
}

func selectLauncher() (string, error) {
	system := make([]uint16, 260)
	n, _, err := syscall.NewLazyDLL("kernel32.dll").NewProc("GetSystemDirectoryW").Call(
		uintptr(unsafe.Pointer(&system[0])), uintptr(len(system)))
	if n == 0 || n >= uintptr(len(system)) {
		return "", err
	}
	script := `Add-Type -AssemblyName System.Windows.Forms
$d=New-Object Windows.Forms.OpenFileDialog
$d.Title='请选择移动后的 CFH.exe'
$d.Filter='CFH.exe|CFH.exe'
if($d.ShowDialog() -eq 'OK') {
    [Console]::OutputEncoding=New-Object Text.UTF8Encoding
    [Console]::Write($d.FileName)
}`
	command := exec.Command(filepath.Join(syscall.UTF16ToString(system), "WindowsPowerShell", "v1.0", "powershell.exe"),
		"-NoProfile", "-STA", "-Command", script)
	command.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000}
	selected, err := command.Output()
	return strings.TrimSpace(string(selected)), err
}

func run() error {
	self, err := os.Executable()
	if err != nil {
		return err
	}
	data, err := os.ReadFile(filepath.Join(filepath.Dir(self), "package-path.txt"))
	if err != nil && !os.IsNotExist(err) {
		return err
	}
	target := strings.TrimSpace(strings.TrimPrefix(string(data), "\ufeff"))
	if !validLauncher(target) {
		target, err = selectLauncher()
		if err != nil || target == "" {
			return err
		}
		if !validLauncher(target) {
			return errors.New("请先完整解压 CFH，再选择解压目录中的 CFH.exe。")
		}
	}
	command := exec.Command(target)
	command.Dir = filepath.Dir(target)
	return command.Start()
}

func main() {
	if err := run(); err != nil {
		title, _ := syscall.UTF16PtrFromString("CFH")
		body, _ := syscall.UTF16PtrFromString(err.Error())
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0,
			uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(title)), 16)
	}
}
