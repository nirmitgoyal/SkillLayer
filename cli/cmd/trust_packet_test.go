package cmd

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"github.com/onyx-dot-app/onyx/cli/internal/exitcodes"
	"github.com/onyx-dot-app/onyx/cli/internal/testutil"
)

func TestTrustPacketValidateCommandValid(t *testing.T) {
	root := writeCommandValidPacket(t)
	ios, out, _ := testutil.TestIOStreams()
	cmd := newTrustPacketCmd(ios)
	cmd.SetArgs([]string{"validate", root})
	cmd.SilenceErrors = true
	cmd.SilenceUsage = true

	if err := cmd.Execute(); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if !strings.Contains(out.String(), "Trust packet valid") {
		t.Fatalf("expected valid output, got %q", out.String())
	}
}

func TestTrustPacketValidateCommandInvalid(t *testing.T) {
	root := writeCommandValidPacket(t)
	if err := os.Remove(filepath.Join(root, "REVIEW.md")); err != nil {
		t.Fatal(err)
	}
	ios, _, errOut := testutil.TestIOStreams()
	cmd := newTrustPacketCmd(ios)
	cmd.SetArgs([]string{"validate", root})
	cmd.SilenceErrors = true
	cmd.SilenceUsage = true

	err := cmd.Execute()
	if err == nil {
		t.Fatal("expected invalid trust packet error")
	}
	exitErr, ok := err.(*exitcodes.ExitError)
	if !ok {
		t.Fatalf("expected ExitError, got %T", err)
	}
	if exitErr.Code != exitcodes.BadRequest {
		t.Fatalf("exit code = %d, want %d", exitErr.Code, exitcodes.BadRequest)
	}
	if !strings.Contains(errOut.String(), "TP_MISSING_REQUIRED_FILE") {
		t.Fatalf("expected issue output, got %q", errOut.String())
	}
}

func TestTrustPacketDemoCommandValid(t *testing.T) {
	root := writeCommandValidPacket(t)
	ios, out, errOut := testutil.TestIOStreams()
	cmd := newTrustPacketCmd(ios)
	cmd.SetArgs([]string{"demo", root})
	cmd.SilenceErrors = true
	cmd.SilenceUsage = true

	if err := cmd.Execute(); err != nil {
		t.Fatalf("unexpected error: %v\nstderr: %s", err, errOut.String())
	}

	output := out.String()
	for _, want := range []string{
		"Trust packet demo dry run complete",
		"validate: ok",
		"dry-run publish: ok",
		"projection fixture: ok",
		"reviewer UI: open /app/skills/refund_eligibility",
	} {
		if !strings.Contains(output, want) {
			t.Fatalf("expected %q in output:\n%s", want, output)
		}
	}
}

func TestTrustPacketPublishDryRunCommandValid(t *testing.T) {
	root := writeCommandValidPacket(t)
	ios, out, errOut := testutil.TestIOStreams()
	cmd := newTrustPacketCmd(ios)
	cmd.SetArgs([]string{"publish", root, "--draft", "--dry-run"})
	cmd.SilenceErrors = true
	cmd.SilenceUsage = true

	if err := cmd.Execute(); err != nil {
		t.Fatalf("unexpected error: %v\nstderr: %s", err, errOut.String())
	}

	output := out.String()
	for _, want := range []string{
		"# refund_eligibility trust packet",
		"Draft review PR for `refund_eligibility`.",
		"## Runtime Install/Test Instructions",
		"Swish owns runtime testing",
		"No GitHub writes were performed.",
	} {
		if !strings.Contains(output, want) {
			t.Fatalf("expected %q in output:\n%s", want, output)
		}
	}
}

func TestTrustPacketPublishRequiresDraftDryRunFlags(t *testing.T) {
	root := writeCommandValidPacket(t)
	ios, _, _ := testutil.TestIOStreams()
	cmd := newTrustPacketCmd(ios)
	cmd.SetArgs([]string{"publish", root, "--draft"})
	cmd.SilenceErrors = true
	cmd.SilenceUsage = true

	err := cmd.Execute()
	if err == nil {
		t.Fatal("expected publish without --dry-run to fail")
	}
	if !strings.Contains(err.Error(), "requires --draft and --dry-run") {
		t.Fatalf("unexpected error: %v", err)
	}
}

func writeCommandValidPacket(t *testing.T) string {
	t.Helper()
	root := t.TempDir()
	writeCommandFile(t, filepath.Join(root, "trust_packet.json"), readCommandCanonicalPacket(t))
	writeCommandFile(t, filepath.Join(root, "SKILL.md"), "# refund_eligibility\n")
	writeCommandFile(t, filepath.Join(root, "approved_sources.json"), "[]")
	writeCommandFile(t, filepath.Join(root, "sources.json"), "[]")
	writeCommandFile(t, filepath.Join(root, "edge_cases.md"), "# Edge Cases\n")
	writeCommandFile(t, filepath.Join(root, "tests", "test_contract_cases.py"), "def test_ok():\n    assert True\n")
	writeCommandFile(t, filepath.Join(root, "runtimes", "elevenlabs.md"), "# ElevenLabs Runtime Profile\n\nSwish owns runtime testing for this V1 profile.\n")
	writeCommandFile(t, filepath.Join(root, "REVIEW.md"), "# Review\n")
	return root
}

func readCommandCanonicalPacket(t *testing.T) string {
	t.Helper()
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("locate current test file")
	}
	packetPath := filepath.Join(
		filepath.Dir(file),
		"..",
		"..",
		"backend",
		"tests",
		"fixtures",
		"trust_packet",
		"refund_eligibility_valid",
		"trust_packet.json",
	)
	packetBytes, err := os.ReadFile(packetPath)
	if err != nil {
		t.Fatalf("read canonical packet fixture: %v", err)
	}
	return string(packetBytes)
}

func writeCommandFile(t *testing.T, path string, content string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
		t.Fatal(err)
	}
}
