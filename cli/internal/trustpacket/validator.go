package trustpacket

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

var requiredFiles = []string{
	"trust_packet.json",
	"SKILL.md",
	"approved_sources.json",
	"sources.json",
	"edge_cases.md",
	"REVIEW.md",
}

var runtimeCitationMarkers = []string{
	"http://",
	"https://",
	"source_id",
	"sources.json",
	"approved_sources.json",
	"retrieval_snippet",
}

var sha256Pattern = regexp.MustCompile(`^sha256:[a-f0-9]{64}$`)
var slugPattern = regexp.MustCompile(`^[a-z0-9][a-z0-9_-]*$`)

var errFoundNonEmptyFile = errors.New("found non-empty file")

type Issue struct {
	Code    string
	Message string
}

type Result struct {
	Valid  bool
	Issues []Issue
}

type packet struct {
	SchemaVersion    string            `json:"schema_version"`
	SkillSlug        string            `json:"skill_slug"`
	GeneratedAt      string            `json:"generated_at"`
	SourceBundleHash string            `json:"source_bundle_hash"`
	ReviewStatus     string            `json:"review_status"`
	ApprovedSources  []approvedSource  `json:"approved_sources"`
	Evidence         []evidenceSnippet `json:"evidence"`
	Claims           []policyClaim     `json:"claims"`
	Tests            []generatedTest   `json:"tests"`
	Blockers         []reviewBlocker   `json:"blockers"`
	RuntimeProfiles  []runtimeProfile  `json:"runtime_profiles"`
}

type approvedSource struct {
	SourceID                string   `json:"source_id"`
	SourceType              string   `json:"source_type"`
	Title                   string   `json:"title"`
	URLOrDocumentID         string   `json:"url_or_document_id"`
	ApprovedBy              string   `json:"approved_by"`
	ApprovedAt              string   `json:"approved_at"`
	AllowedScope            string   `json:"allowed_scope"`
	AllowedDataPoints       []string `json:"allowed_data_points"`
	ConnectorOrImportSource string   `json:"connector_or_import_source"`
}

type evidenceSnippet struct {
	ID               string   `json:"id"`
	SourceID         string   `json:"source_id"`
	ClaimIDs         []string `json:"claim_ids"`
	RetrievalSnippet string   `json:"retrieval_snippet"`
	SyncedAt         string   `json:"synced_at"`
	ContentHash      string   `json:"content_hash"`
}

type policyClaim struct {
	ID          string   `json:"id"`
	Text        string   `json:"text"`
	EvidenceIDs []string `json:"evidence_ids"`
	BlockerIDs  []string `json:"blocker_ids"`
}

type generatedTest struct {
	ID               string   `json:"id"`
	Name             string   `json:"name"`
	ExpectedBehavior string   `json:"expected_behavior"`
	Status           string   `json:"status"`
	ClaimIDs         []string `json:"claim_ids"`
	EvidenceIDs      []string `json:"evidence_ids"`
}

type runtimeProfile struct {
	Runtime             string `json:"runtime"`
	ProfilePath         string `json:"profile_path"`
	InstallInstructions string `json:"install_instructions"`
	TestInstructions    string `json:"test_instructions"`
	Owner               string `json:"owner"`
}

type reviewBlocker struct {
	ID        string   `json:"id"`
	Code      string   `json:"code"`
	Message   string   `json:"message"`
	Owner     string   `json:"owner"`
	Retryable *bool    `json:"retryable"`
	ClaimIDs  []string `json:"claim_ids"`
}

func ValidateFolder(root string) Result {
	issues := []Issue{}

	for _, rel := range requiredFiles {
		if info, err := os.Stat(filepath.Join(root, rel)); err != nil || info.IsDir() {
			issues = append(issues, Issue{
				Code:    "TP_MISSING_REQUIRED_FILE",
				Message: fmt.Sprintf("missing required file: %s", filepath.ToSlash(rel)),
			})
		}
	}
	if !hasNonEmptyFileUnder(filepath.Join(root, "tests"), "test_*.py") {
		issues = append(issues, Issue{
			Code:    "TP_MISSING_REQUIRED_FILE",
			Message: "missing required file: tests/test_*.py",
		})
	}

	packetPath := filepath.Join(root, "trust_packet.json")
	packetBytes, err := os.ReadFile(packetPath)
	var p packet
	if err == nil {
		var raw map[string]json.RawMessage
		if err := json.Unmarshal(packetBytes, &raw); err != nil {
			issues = append(issues, Issue{Code: "TP_SCHEMA_INVALID", Message: err.Error()})
		} else if err := decodePacket(packetBytes, &p); err != nil {
			issues = append(issues, Issue{Code: "TP_SCHEMA_INVALID", Message: err.Error()})
		} else {
			issues = append(issues, validatePacket(p, raw, root)...)
		}
	}

	skillBytes, err := os.ReadFile(filepath.Join(root, "SKILL.md"))
	if err == nil {
		lower := strings.ToLower(string(skillBytes))
		for _, marker := range runtimeCitationMarkers {
			if strings.Contains(lower, marker) {
				issues = append(issues, Issue{
					Code:    "TP_RUNTIME_SKILL_HAS_CITATION",
					Message: "runtime SKILL.md contains review-only source material",
				})
				break
			}
		}
	}

	return Result{Valid: len(issues) == 0, Issues: issues}
}

func hasNonEmptyFileUnder(dir string, pattern string) bool {
	err := filepath.Walk(dir, func(path string, info os.FileInfo, err error) error {
		if err != nil || info == nil || info.IsDir() {
			return nil
		}
		if matched, _ := filepath.Match(pattern, info.Name()); matched && info.Mode().IsRegular() && info.Size() > 0 {
			return errFoundNonEmptyFile
		}
		return nil
	})
	return errors.Is(err, errFoundNonEmptyFile)
}

func decodePacket(packetBytes []byte, p *packet) error {
	decoder := json.NewDecoder(strings.NewReader(string(packetBytes)))
	decoder.DisallowUnknownFields()
	return decoder.Decode(p)
}

func validatePacket(p packet, raw map[string]json.RawMessage, root string) []Issue {
	issues := []Issue{}
	issues = validateExplicitNullLists(issues, raw)
	if p.SchemaVersion != "trust_packet.v1" {
		issues = appendSchemaIssue(issues, "schema_version must be trust_packet.v1")
	}
	if !slugPattern.MatchString(p.SkillSlug) {
		issues = appendSchemaIssue(issues, "skill_slug must use lowercase letters, numbers, underscores, or hyphens")
	}
	if !validReviewStatus(p.ReviewStatus) {
		issues = appendSchemaIssue(issues, "review_status must be one of draft, blocked, validation_failed, stale, ready")
	}
	if p.GeneratedAt == "" {
		issues = appendSchemaIssue(issues, "generated_at is required")
	}
	if !sha256Pattern.MatchString(p.SourceBundleHash) {
		issues = appendSchemaIssue(issues, "source_bundle_hash must match sha256:<64 lowercase hex chars>")
	}
	if len(p.ApprovedSources) == 0 {
		issues = appendSchemaIssue(issues, "approved_sources must not be empty")
	}
	if len(p.Evidence) == 0 {
		issues = appendSchemaIssue(issues, "evidence must not be empty")
	}
	if len(p.Claims) == 0 {
		issues = appendSchemaIssue(issues, "claims must not be empty")
	}
	if len(p.Tests) == 0 {
		issues = appendSchemaIssue(issues, "tests must not be empty")
	}
	if blockersRaw, ok := raw["blockers"]; !ok {
		issues = appendSchemaIssue(issues, "blockers field is required")
	} else if !isJSONArray(blockersRaw) {
		issues = appendSchemaIssue(issues, "blockers must be a list")
	}
	if len(p.RuntimeProfiles) == 0 {
		issues = appendSchemaIssue(issues, "runtime_profiles must not be empty")
	}
	if len(p.Tests) < 5 {
		issues = append(issues, Issue{
			Code:    "TP_TOO_FEW_TESTS",
			Message: fmt.Sprintf("expected at least 5 tests, found %d", len(p.Tests)),
		})
	}
	if p.ReviewStatus == "ready" && len(p.Blockers) > 0 {
		issues = append(issues, Issue{
			Code:    "TP_IMPOSSIBLE_READY_STATE",
			Message: "ready trust packet cannot contain blockers",
		})
	}
	issues = validateApprovedSources(issues, p.ApprovedSources)
	issues = validateEvidence(issues, p.Evidence)
	issues = validateClaims(issues, p.Claims)
	issues = validateBlockers(issues, p.Blockers)
	issues = validateTests(issues, p.Tests)
	issues = validateRelationships(issues, p)
	issues = validateRuntimeProfiles(issues, p.RuntimeProfiles, root)
	return issues
}

func isJSONArray(raw json.RawMessage) bool {
	return strings.HasPrefix(strings.TrimSpace(string(raw)), "[")
}

func isJSONNull(raw json.RawMessage) bool {
	return strings.TrimSpace(string(raw)) == "null"
}

func validateExplicitNullLists(issues []Issue, raw map[string]json.RawMessage) []Issue {
	issues = validateNestedListFields(issues, raw, "claims", []string{"evidence_ids", "blocker_ids"})
	issues = validateNestedListFields(issues, raw, "tests", []string{"evidence_ids"})
	issues = validateNestedListFields(issues, raw, "blockers", []string{"claim_ids"})
	return issues
}

func validateNestedListFields(
	issues []Issue,
	raw map[string]json.RawMessage,
	collectionName string,
	fieldNames []string,
) []Issue {
	collectionRaw, ok := raw[collectionName]
	if !ok || isJSONNull(collectionRaw) {
		return issues
	}
	var items []map[string]json.RawMessage
	if err := json.Unmarshal(collectionRaw, &items); err != nil {
		return issues
	}
	for _, item := range items {
		for _, fieldName := range fieldNames {
			if fieldRaw, ok := item[fieldName]; ok && isJSONNull(fieldRaw) {
				issues = appendSchemaIssue(issues, fmt.Sprintf("%s.%s must be a list when present", collectionName, fieldName))
			}
		}
	}
	return issues
}

func appendSchemaIssue(issues []Issue, message string) []Issue {
	return append(issues, Issue{Code: "TP_SCHEMA_INVALID", Message: message})
}

func validateApprovedSources(issues []Issue, sources []approvedSource) []Issue {
	ids := []string{}
	for _, source := range sources {
		ids = append(ids, source.SourceID)
		if source.SourceID == "" ||
			!validSourceType(source.SourceType) ||
			source.Title == "" ||
			source.URLOrDocumentID == "" ||
			source.ApprovedBy == "" ||
			source.ApprovedAt == "" ||
			source.AllowedScope == "" ||
			len(source.AllowedDataPoints) == 0 ||
			source.ConnectorOrImportSource == "" {
			issues = appendSchemaIssue(issues, "approved source fields must be non-empty and source_type must be valid")
		}
	}
	return validateUniqueIDs(issues, "approved source", ids)
}

func validateEvidence(issues []Issue, evidence []evidenceSnippet) []Issue {
	ids := []string{}
	for _, snippet := range evidence {
		ids = append(ids, snippet.ID)
		if snippet.ID == "" ||
			snippet.SourceID == "" ||
			len(snippet.ClaimIDs) == 0 ||
			snippet.RetrievalSnippet == "" ||
			snippet.SyncedAt == "" ||
			!sha256Pattern.MatchString(snippet.ContentHash) {
			issues = appendSchemaIssue(issues, "evidence fields must be non-empty and content_hash must be sha256")
		}
	}
	return validateUniqueIDs(issues, "evidence", ids)
}

func validateClaims(issues []Issue, claims []policyClaim) []Issue {
	ids := []string{}
	for _, claim := range claims {
		ids = append(ids, claim.ID)
		if claim.ID == "" || claim.Text == "" {
			issues = appendSchemaIssue(issues, "claim id and text must be non-empty")
		}
		if len(claim.EvidenceIDs) == 0 && len(claim.BlockerIDs) == 0 {
			issues = appendSchemaIssue(issues, fmt.Sprintf("claim %s must have evidence or a blocker", claim.ID))
		}
	}
	return validateUniqueIDs(issues, "claim", ids)
}

func validateBlockers(issues []Issue, blockers []reviewBlocker) []Issue {
	ids := []string{}
	for _, blocker := range blockers {
		ids = append(ids, blocker.ID)
		if blocker.ID == "" || blocker.Code == "" || blocker.Message == "" || blocker.Owner == "" || blocker.Retryable == nil {
			issues = appendSchemaIssue(issues, "blocker fields must be non-empty and retryable is required")
		}
	}
	return validateUniqueIDs(issues, "blocker", ids)
}

func validateTests(issues []Issue, tests []generatedTest) []Issue {
	ids := []string{}
	for _, generatedTest := range tests {
		ids = append(ids, generatedTest.ID)
		if generatedTest.ID == "" ||
			generatedTest.Name == "" ||
			generatedTest.ExpectedBehavior == "" ||
			!validTestStatus(generatedTest.Status) ||
			len(generatedTest.ClaimIDs) == 0 {
			issues = appendSchemaIssue(issues, "test fields must be non-empty and status must be valid")
		}
	}
	return validateUniqueIDs(issues, "generated test", ids)
}

func validateUniqueIDs(issues []Issue, namespace string, ids []string) []Issue {
	seen := map[string]bool{}
	for _, id := range ids {
		if id == "" {
			continue
		}
		if seen[id] {
			return appendSchemaIssue(issues, fmt.Sprintf("duplicate %s id %s", namespace, id))
		}
		seen[id] = true
	}
	return issues
}

func validateRelationships(issues []Issue, p packet) []Issue {
	sourceIDs := map[string]bool{}
	for _, source := range p.ApprovedSources {
		sourceIDs[source.SourceID] = true
	}
	evidenceIDs := map[string]evidenceSnippet{}
	for _, snippet := range p.Evidence {
		evidenceIDs[snippet.ID] = snippet
	}
	claimIDs := map[string]policyClaim{}
	for _, claim := range p.Claims {
		claimIDs[claim.ID] = claim
	}
	blockerIDs := map[string]bool{}
	for _, blocker := range p.Blockers {
		blockerIDs[blocker.ID] = true
	}

	for _, snippet := range p.Evidence {
		if !sourceIDs[snippet.SourceID] {
			issues = appendSchemaIssue(issues, fmt.Sprintf("evidence %s references unapproved source %s", snippet.ID, snippet.SourceID))
		}
		for _, claimID := range snippet.ClaimIDs {
			claim, ok := claimIDs[claimID]
			if !ok {
				issues = appendSchemaIssue(issues, fmt.Sprintf("evidence %s references unknown claim %s", snippet.ID, claimID))
				continue
			}
			if !contains(claim.EvidenceIDs, snippet.ID) {
				issues = appendSchemaIssue(issues, fmt.Sprintf("claim %s does not list evidence %s", claim.ID, snippet.ID))
			}
		}
	}

	for _, claim := range p.Claims {
		for _, evidenceID := range claim.EvidenceIDs {
			snippet, ok := evidenceIDs[evidenceID]
			if !ok {
				issues = appendSchemaIssue(issues, fmt.Sprintf("claim %s references unknown evidence %s", claim.ID, evidenceID))
				continue
			}
			if !contains(snippet.ClaimIDs, claim.ID) {
				issues = appendSchemaIssue(issues, fmt.Sprintf("evidence %s does not list claim %s", snippet.ID, claim.ID))
			}
		}
		for _, blockerID := range claim.BlockerIDs {
			if !blockerIDs[blockerID] {
				issues = appendSchemaIssue(issues, fmt.Sprintf("claim %s references unknown blocker %s", claim.ID, blockerID))
			}
		}
	}

	for _, blocker := range p.Blockers {
		for _, claimID := range blocker.ClaimIDs {
			if _, ok := claimIDs[claimID]; !ok {
				issues = appendSchemaIssue(issues, fmt.Sprintf("blocker %s references unknown claim %s", blocker.ID, claimID))
			}
		}
	}

	for _, generatedTest := range p.Tests {
		for _, claimID := range generatedTest.ClaimIDs {
			if _, ok := claimIDs[claimID]; !ok {
				issues = appendSchemaIssue(issues, fmt.Sprintf("test %s references unknown claim %s", generatedTest.ID, claimID))
			}
		}
		for _, evidenceID := range generatedTest.EvidenceIDs {
			if _, ok := evidenceIDs[evidenceID]; !ok {
				issues = appendSchemaIssue(issues, fmt.Sprintf("test %s references unknown evidence %s", generatedTest.ID, evidenceID))
			}
		}
	}

	return issues
}

func validateRuntimeProfiles(issues []Issue, profiles []runtimeProfile, root string) []Issue {
	for _, profile := range profiles {
		if !slugPattern.MatchString(profile.Runtime) ||
			profile.ProfilePath == "" ||
			profile.InstallInstructions == "" ||
			profile.TestInstructions == "" ||
			strings.TrimSpace(profile.Owner) == "" {
			issues = appendSchemaIssue(issues, "runtime profile fields must be non-empty and runtime must use lowercase letters, numbers, underscores, or hyphens")
			continue
		}
		if !safeRelativePath(profile.ProfilePath) {
			issues = appendSchemaIssue(issues, "runtime profile_path must be a relative path inside the trust packet folder")
			continue
		}
		if !nonEmptyFile(filepath.Join(root, filepath.FromSlash(profile.ProfilePath))) {
			issues = append(issues, Issue{
				Code:    "TP_MISSING_REQUIRED_FILE",
				Message: fmt.Sprintf("missing runtime profile file: %s", filepath.ToSlash(profile.ProfilePath)),
			})
		}
	}
	return issues
}

func safeRelativePath(path string) bool {
	cleaned := filepath.Clean(filepath.FromSlash(path))
	return cleaned != "." &&
		cleaned != ".." &&
		!filepath.IsAbs(cleaned) &&
		!strings.HasPrefix(cleaned, ".."+string(os.PathSeparator))
}

func nonEmptyFile(path string) bool {
	info, err := os.Stat(path)
	return err == nil && info.Mode().IsRegular() && info.Size() > 0
}

func validReviewStatus(status string) bool {
	switch status {
	case "draft", "blocked", "validation_failed", "stale", "ready":
		return true
	default:
		return false
	}
}

func validSourceType(sourceType string) bool {
	switch sourceType {
	case "notion", "document", "slack", "support", "other":
		return true
	default:
		return false
	}
}

func validTestStatus(status string) bool {
	switch status {
	case "pass", "fail", "needs_source":
		return true
	default:
		return false
	}
}

func contains(values []string, target string) bool {
	for _, value := range values {
		if value == target {
			return true
		}
	}
	return false
}
