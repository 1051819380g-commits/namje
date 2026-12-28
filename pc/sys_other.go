//go:build !windows

package main

import (
	"fmt"
	"os"
	"os/exec"
)

const canInstall = false

func hide(c *exec.Cmd) *exec.Cmd                           { return c }
func openBrowser(string)                                   {}
func alert(m string)                                       { fmt.Println(m) }
func dataDir() string                                      { return os.Getenv("BAECHI_DATA") }
func askInstall(...string) error                           { return errStr("Windows에서만 됩니다") }
func currentUser() string                                  { return "" }
func elevated(mode, user, port string, ready func()) error { return nil }
func elevatedRemove() error                                { return nil }
