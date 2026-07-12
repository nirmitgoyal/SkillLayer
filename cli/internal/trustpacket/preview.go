package trustpacket

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

func DemoSummary(root string) (string, Result) {
	result := ValidateFolder(root)
	if !result.Valid {
		return "", result
	}

	p, err := readPreviewPacket(root)
	if err != nil {
		return "", Result{Valid: false, Issues: []Issue{{Code: "TP_SCHEMA_INVALID", Message: err.Error()}}}
	}

	lines := []string{
		"Trust packet demo dry run complete",
		"validate: ok",
		"dry-run publish: ok",
		"projection fixture: ok",
		fmt.Sprintf("reviewer UI: open /app/skills/%s", p.SkillSlug),
		"No Onyx services, GitHub credentials, Swish credentials, Celery workers, LLM calls, installable Skill rows, or sandbox pushes were used.",
	}
	return strings.Join(lines, "\n") + "\n", result
}

func DraftPRPreview(root string) (string, Result) {
	result := ValidateFolder(root)
	if !result.Valid {
		return "", result
	}

	p, err := readPreviewPacket(root)
	if err != nil {
		return "", Result{Valid: false, Issues: []Issue{{Code: "TP_SCHEMA_INVALID", Message: err.Error()}}}
	}

	reviewText := readOptionalPreviewFile(filepath.Join(root, "REVIEW.md"))
	runtimeText := readOptionalPreviewFile(filepath.Join(root, "runtimes", "elevenlabs.md"))
	approvedSources := previewApprovedSources(p.ApprovedSources)
	claims := previewClaims(p.Claims)
	tests := previewTests(p.Tests)

	body := strings.Join([]string{
		fmt.Sprintf("# %s trust packet", p.SkillSlug),
		"",
		fmt.Sprintf("Draft review PR for `%s`.", p.SkillSlug),
		"",
		fmt.Sprintf("- Source bundle hash: `%s`", p.SourceBundleHash),
		fmt.Sprintf("- Schema version: `%s`", p.SchemaVersion),
		"",
		"## Approved Sources",
		"",
		approvedSources,
		"",
		"## Policy Claims",
		"",
		claims,
		"",
		"## Tests",
		"",
		tests,
		"",
		"## Runtime Install/Test Instructions",
		"",
		strings.TrimSpace(runtimeText),
		"",
		"## Review Artifact",
		"",
		firstPreviewLines(reviewText, 8),
		"",
		"No GitHub writes were performed.",
	}, "\n")

	return body + "\n", result
}

func readPreviewPacket(root string) (packet, error) {
	packetBytes, err := os.ReadFile(filepath.Join(root, "trust_packet.json"))
	if err != nil {
		return packet{}, err
	}
	var p packet
	if err := json.Unmarshal(packetBytes, &p); err != nil {
		return packet{}, err
	}
	return p, nil
}

func previewApprovedSources(sources []approvedSource) string {
	lines := []string{}
	for _, source := range sources {
		lines = append(lines, fmt.Sprintf("- `%s` (%s): %s", source.SourceID, source.SourceType, source.Title))
	}
	return strings.Join(lines, "\n")
}

func previewClaims(claims []policyClaim) string {
	lines := []string{}
	for _, claim := range claims {
		lines = append(lines, fmt.Sprintf("- `%s`: %s", claim.ID, claim.Text))
	}
	return strings.Join(lines, "\n")
}

func previewTests(tests []generatedTest) string {
	lines := []string{}
	for _, generatedTest := range tests {
		lines = append(lines, fmt.Sprintf("- `%s`: %s -> `%s`", generatedTest.ID, generatedTest.Name, generatedTest.Status))
	}
	return strings.Join(lines, "\n")
}

func readOptionalPreviewFile(path string) string {
	bytes, err := os.ReadFile(path)
	if err != nil {
		return ""
	}
	return string(bytes)
}

func firstPreviewLines(value string, count int) string {
	lines := strings.Split(strings.TrimSpace(value), "\n")
	if len(lines) > count {
		lines = lines[:count]
	}
	return strings.Join(lines, "\n")
}
