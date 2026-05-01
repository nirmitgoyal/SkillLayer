ALTER TABLE skill_versions ADD COLUMN IF NOT EXISTS compiled_yaml text;

ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_skill_id_fkey;
ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_workspace_skill_fkey;
ALTER TABLE skill_reviews DROP CONSTRAINT IF EXISTS skill_reviews_skill_id_fkey;
ALTER TABLE skill_reviews DROP CONSTRAINT IF EXISTS skill_reviews_workspace_skill_fkey;
ALTER TABLE skill_conflicts DROP CONSTRAINT IF EXISTS skill_conflicts_skill_id_fkey;
ALTER TABLE skill_conflicts DROP CONSTRAINT IF EXISTS skill_conflicts_workspace_skill_fkey;

ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_skill_id_version_key;
ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_workspace_skill_version_key;
ALTER TABLE skill_versions DROP CONSTRAINT IF EXISTS skill_versions_pkey;
ALTER TABLE skills DROP CONSTRAINT IF EXISTS skills_pkey;

WITH referenced_skills AS (
  SELECT
    workspace_id,
    skill_id AS id,
    skill_json -> 'skill' ->> 'title' AS title,
    skill_json -> 'skill' ->> 'domain' AS domain,
    owner_id
  FROM skill_versions
  UNION ALL
  SELECT workspace_id, skill_id AS id, NULL AS title, NULL AS domain, owner_id
  FROM skill_reviews
  UNION ALL
  SELECT workspace_id, skill_id AS id, NULL AS title, NULL AS domain, NULL AS owner_id
  FROM skill_conflicts
),
missing_skills AS (
  SELECT DISTINCT ON (referenced_skills.workspace_id, referenced_skills.id)
    referenced_skills.workspace_id,
    referenced_skills.id,
    COALESCE(referenced_skills.title, template_skills.title, referenced_skills.id) AS title,
    COALESCE(referenced_skills.domain, template_skills.domain, 'Unknown') AS domain,
    COALESCE(referenced_skills.owner_id, template_skills.owner_id) AS owner_id,
    COALESCE(template_skills.created_at, now()) AS created_at
  FROM referenced_skills
  LEFT JOIN skills existing_skills
    ON existing_skills.workspace_id = referenced_skills.workspace_id
   AND existing_skills.id = referenced_skills.id
  LEFT JOIN skills template_skills
    ON template_skills.id = referenced_skills.id
  WHERE existing_skills.id IS NULL
  ORDER BY referenced_skills.workspace_id, referenced_skills.id
)
INSERT INTO skills (workspace_id, id, title, domain, owner_id, created_at)
SELECT workspace_id, id, title, domain, owner_id, created_at
FROM missing_skills;

ALTER TABLE skills ADD CONSTRAINT skills_pkey PRIMARY KEY (workspace_id, id);
ALTER TABLE skill_versions ADD CONSTRAINT skill_versions_pkey PRIMARY KEY (workspace_id, id);
ALTER TABLE skill_versions
  ADD CONSTRAINT skill_versions_workspace_skill_fkey
  FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE;
ALTER TABLE skill_versions
  ADD CONSTRAINT skill_versions_workspace_skill_version_key
  UNIQUE (workspace_id, skill_id, version);
ALTER TABLE skill_reviews
  ADD CONSTRAINT skill_reviews_workspace_skill_fkey
  FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE;
ALTER TABLE skill_conflicts
  ADD CONSTRAINT skill_conflicts_workspace_skill_fkey
  FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE;
