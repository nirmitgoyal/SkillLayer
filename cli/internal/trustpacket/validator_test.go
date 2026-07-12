package trustpacket

import (
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func writeValidPacket(t *testing.T) string {
	t.Helper()
	root := t.TempDir()
	mustWrite(t, filepath.Join(root, "trust_packet.json"), canonicalPacketJSON(t))
	mustWrite(t, filepath.Join(root, "SKILL.md"), "# refund_eligibility\n\nReturn eligible, ineligible, or needs_escalation.\n")
	mustWrite(t, filepath.Join(root, "approved_sources.json"), "[]")
	mustWrite(t, filepath.Join(root, "sources.json"), "[]")
	mustWrite(t, filepath.Join(root, "edge_cases.md"), "# Edge Cases\n")
	mustWrite(t, filepath.Join(root, "tests", "test_contract_cases.py"), "def test_ok():\n    assert True\n")
	mustWrite(t, filepath.Join(root, "runtimes", "elevenlabs.md"), "# ElevenLabs Runtime Profile\n")
	mustWrite(t, filepath.Join(root, "REVIEW.md"), "# Review\n")
	return root
}

func mustWrite(t *testing.T, path string, content string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatalf("mkdir %s: %v", path, err)
	}
	if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
		t.Fatalf("write %s: %v", path, err)
	}
}

func TestValidateFolderValid(t *testing.T) {
	result := ValidateFolder(writeValidPacket(t))

	if !result.Valid {
		t.Fatalf("expected valid packet, got issues: %+v", result.Issues)
	}
}

func TestValidateFolderMissingFile(t *testing.T) {
	root := writeValidPacket(t)
	if err := os.Remove(filepath.Join(root, "REVIEW.md")); err != nil {
		t.Fatal(err)
	}

	result := ValidateFolder(root)

	if result.Valid {
		t.Fatal("expected invalid packet")
	}
	if result.Issues[0].Code != "TP_MISSING_REQUIRED_FILE" {
		t.Fatalf("issue code = %s, want TP_MISSING_REQUIRED_FILE", result.Issues[0].Code)
	}
}

func TestValidateFolderRuntimeCitation(t *testing.T) {
	root := writeValidPacket(t)
	mustWrite(t, filepath.Join(root, "SKILL.md"), "Use source_id src_notion_refund_policy.\n")

	result := ValidateFolder(root)

	if !hasIssue(result, "TP_RUNTIME_SKILL_HAS_CITATION") {
		t.Fatalf("expected citation issue, got %+v", result.Issues)
	}
}

func TestValidateFolderAcceptsGenericSkillAndRuntimeProfile(t *testing.T) {
	root := writeValidPacket(t)
	mustWrite(t, filepath.Join(root, "trust_packet.json"), mutatedPacketJSON(t, func(packet map[string]any) {
		packet["skill_slug"] = "invoice_triage"
		runtimeProfiles := packet["runtime_profiles"].([]any)
		runtimeProfile := runtimeProfiles[0].(map[string]any)
		runtimeProfile["runtime"] = "voice_agent"
		runtimeProfile["profile_path"] = "runtimes/voice_agent.md"
		runtimeProfile["owner"] = "customer-ops"
	}))
	mustWrite(t, filepath.Join(root, "runtimes", "voice_agent.md"), "# Voice Agent Runtime Profile\n")

	result := ValidateFolder(root)

	if !result.Valid {
		t.Fatalf("expected generic packet to be valid, got issues: %+v", result.Issues)
	}
}

func TestValidateFolderTooFewTests(t *testing.T) {
	root := writeValidPacket(t)
	mustWrite(t, filepath.Join(root, "trust_packet.json"), packetJSONWithFourTests(t))

	result := ValidateFolder(root)

	if !hasIssue(result, "TP_TOO_FEW_TESTS") {
		t.Fatalf("expected too few tests issue, got %+v", result.Issues)
	}
}

func TestValidateFolderRejectsMinimalPacket(t *testing.T) {
	root := writeValidPacket(t)
	mustWrite(t, filepath.Join(root, "trust_packet.json"), minimalPacketJSON)

	result := ValidateFolder(root)

	if !hasIssue(result, "TP_SCHEMA_INVALID") {
		t.Fatalf("expected schema invalid issue, got %+v", result.Issues)
	}
}

func TestValidateFolderRejectsSchemaParityGaps(t *testing.T) {
	tests := []struct {
		name   string
		mutate func(map[string]any)
	}{
		{
			name: "extra top-level field",
			mutate: func(packet map[string]any) {
				packet["unexpected"] = true
			},
		},
		{
			name: "invalid review_status",
			mutate: func(packet map[string]any) {
				packet["review_status"] = "approved"
			},
		},
		{
			name: "invalid source_type",
			mutate: func(packet map[string]any) {
				approvedSources := packet["approved_sources"].([]any)
				approvedSources[0].(map[string]any)["source_type"] = "wiki"
			},
		},
		{
			name: "invalid test status",
			mutate: func(packet map[string]any) {
				generatedTests := packet["tests"].([]any)
				generatedTests[0].(map[string]any)["status"] = "ok"
			},
		},
		{
			name: "blank runtime",
			mutate: func(packet map[string]any) {
				runtimeProfiles := packet["runtime_profiles"].([]any)
				runtimeProfiles[0].(map[string]any)["runtime"] = ""
			},
		},
		{
			name: "blank runtime owner",
			mutate: func(packet map[string]any) {
				runtimeProfiles := packet["runtime_profiles"].([]any)
				runtimeProfiles[0].(map[string]any)["owner"] = ""
			},
		},
		{
			name: "blockers null",
			mutate: func(packet map[string]any) {
				packet["blockers"] = nil
			},
		},
		{
			name: "claim evidence_ids null",
			mutate: func(packet map[string]any) {
				claims := packet["claims"].([]any)
				claims[0].(map[string]any)["evidence_ids"] = nil
			},
		},
		{
			name: "claim blocker_ids null",
			mutate: func(packet map[string]any) {
				claims := packet["claims"].([]any)
				claims[0].(map[string]any)["blocker_ids"] = nil
			},
		},
		{
			name: "test evidence_ids null",
			mutate: func(packet map[string]any) {
				generatedTests := packet["tests"].([]any)
				generatedTests[0].(map[string]any)["evidence_ids"] = nil
			},
		},
		{
			name: "blocker claim_ids null",
			mutate: func(packet map[string]any) {
				packet["review_status"] = "blocked"
				packet["blockers"] = []any{
					map[string]any{
						"id":        "blocker_missing_source",
						"code":      "needs_source",
						"message":   "Needs source approval.",
						"owner":     "skilllayer",
						"retryable": false,
						"claim_ids": nil,
					},
				}
			},
		},
		{
			name: "blocker missing retryable",
			mutate: func(packet map[string]any) {
				packet["review_status"] = "blocked"
				packet["blockers"] = []any{
					map[string]any{
						"id":        "blocker_missing_source",
						"code":      "needs_source",
						"message":   "Needs source approval.",
						"owner":     "skilllayer",
						"claim_ids": []any{"claim_refund_window"},
					},
				}
			},
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			root := writeValidPacket(t)
			mustWrite(t, filepath.Join(root, "trust_packet.json"), mutatedPacketJSON(t, tt.mutate))

			result := ValidateFolder(root)

			if !hasIssue(result, "TP_SCHEMA_INVALID") {
				t.Fatalf("expected schema invalid issue, got %+v", result.Issues)
			}
		})
	}
}

func hasIssue(result Result, code string) bool {
	for _, issue := range result.Issues {
		if issue.Code == code {
			return true
		}
	}
	return false
}

func mutatedPacketJSON(t *testing.T, mutate func(map[string]any)) string {
	t.Helper()
	var packet map[string]any
	if err := json.Unmarshal([]byte(canonicalPacketJSON(t)), &packet); err != nil {
		t.Fatalf("unmarshal canonical packet: %v", err)
	}
	mutate(packet)
	packetBytes, err := json.Marshal(packet)
	if err != nil {
		t.Fatalf("marshal mutated packet: %v", err)
	}
	return string(packetBytes)
}

func canonicalPacketJSON(t *testing.T) string {
	t.Helper()
	_, file, _, ok := runtime.Caller(0)
	if !ok {
		t.Fatal("locate current test file")
	}
	packetPath := filepath.Join(
		filepath.Dir(file),
		"..",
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

func packetJSONWithFourTests(t *testing.T) string {
	t.Helper()
	var packet map[string]any
	if err := json.Unmarshal([]byte(canonicalPacketJSON(t)), &packet); err != nil {
		t.Fatalf("unmarshal canonical packet: %v", err)
	}
	tests, ok := packet["tests"].([]any)
	if !ok {
		t.Fatal("canonical packet tests field is not a list")
	}
	packet["review_status"] = "draft"
	packet["tests"] = tests[:4]
	packetBytes, err := json.Marshal(packet)
	if err != nil {
		t.Fatalf("marshal packet with four tests: %v", err)
	}
	return string(packetBytes)
}

const minimalPacketJSON = `{"schema_version":"trust_packet.v1","skill_slug":"refund_eligibility","review_status":"ready","tests":[{"id":"t1"},{"id":"t2"},{"id":"t3"},{"id":"t4"},{"id":"t5"}],"blockers":[],"runtime_profiles":[{"runtime":"elevenlabs"}]}`
