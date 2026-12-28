package main

import (
	"encoding/xml"
	"strings"
	"testing"
	"unicode/utf16"
)

func TestTaskXML(t *testing.T) {
	for _, m := range []string{"office", "server"} {
		b := taskXML(m, `HAENG&JEONG\\윤 준호`, `C:\Program Files\SchoolBaechi\SchoolBaechi.exe`)
		var u []uint16
		for i := 2; i < len(b); i += 2 {
			u = append(u, uint16(b[i])|uint16(b[i+1])<<8)
		}
		s := strings.Replace(string(utf16.Decode(u)), `encoding="UTF-16"`, `encoding="UTF-8"`, 1)
		var x struct {
			XMLName xml.Name
			Cmd     string `xml:"Actions>Exec>Command"`
			Who     string `xml:"Principals>Principal>UserId"`
		}
		if err := xml.Unmarshal([]byte(s), &x); err != nil || !strings.HasSuffix(x.Cmd, "SchoolBaechi.exe") {
			t.Fatal(m, err, s)
		}
		if (m == "server") != (x.Who == "S-1-5-19") {
			t.Fatal(m, x.Who)
		}
	}
}
