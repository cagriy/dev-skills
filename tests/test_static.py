"""Layer 1: deterministic consistency checks over the skill markdown files.

These encode the cross-file invariants that CLAUDE.md otherwise enforces only
by convention: the storm_quality rubric must judge sections the storm template
actually mandates, section renumberings must not leave stale references, the
plugin-wide mirrored blocks must stay identical, and tracker tokens / eval-type
literals must stay consistent with their consumers.
"""

import re

from helpers import (
    BUG_TRACKER_SKILL,
    C4_SKILL,
    C4_TEMPLATE,
    DESIGN_SKILL,
    E2E_SKILL,
    FEATURE_SKILLS,
    LABEL_SKILL,
    REPO,
    SKILLS,
    TEMPLATES,
    TRACKER_TEMPLATE,
    USAGE_SCRIPT,
    USAGE_SKILL,
    WORKFLOW_SKILL,
    WORKFLOW_TEMPLATE,
    cited_sections,
    design_quality_rubric,
    design_template_sections,
    fenced_blocks,
    plan_quality_rubric,
    plan_template_sections,
    skill_text,
    step_span,
    storm_quality_rubric,
    storm_template_sections,
)

EXPECTED_STORM_SECTIONS = {
    1: "Summary",
    2: "Goals",
    3: "Scope (in / out)",
    4: "High-level technical direction",
    5: "Alternatives considered",
    6: "Risks",
    7: "Open questions for design",
}

EXPECTED_DESIGN_SECTIONS = {
    1: "Summary",
    2: "Goals and non-goals",
    3: "Requirements",
    4: "Background and context",
    5: "Design",
    6: "Alternatives considered",
    7: "Risks and issues",
    8: "Open questions",
    9: "Rollout plan",
}

EXPECTED_PLAN_SECTIONS = [
    "Overview",
    "Development strategy — Test-Driven Development",
    "Requirements coverage map",
    "Stages",
    "Cross-cutting concerns",
    "Verification",
    "Risks and open issues",
    "Planning decisions taken",
    "Deviations from the design",
    "Execution schedule",
]

# The independence tests feature-plan applies pairwise before marking a batch
# of stages *parallel*, in order. Mirrored by name in feature-plan Step 7's
# schedule-soundness review, feature-implement's pre-scan re-check, and the
# plan_quality rubric's schedule item — producer, executor and judge share one
# standard, and a test added to one side is invisible until it reaches all.
EXPECTED_INDEPENDENCE_TESTS = [
    "Disjoint files",
    "No symbol or string-keyed dependency",
    "No shared registration point",
    "Same base state",
    "Category exclusions",
    "Security ordering",
    "No shared test resource",
]

# Per-stage fields of the plan template's Stage blocks that the rubric must judge.
PLAN_STAGE_FIELDS = ("Design references", "Touches", "Steps (TDD)", "Definition of done")

EVAL_TYPES = {
    "storm_quality",
    "design_consistency",
    "design_quality",
    "plan_consistency",
    "plan_quality",
    "code_storm_consistency",
    "code_design_consistency",
    "code_plan_consistency",
}

# The Step 5g self-review lens set of feature-implement, in order; mirrored
# (in shorthand) in the subagent contract's Discipline bullet, the Constraints
# section, the frontmatter description, and README.md.
EXPECTED_SELF_REVIEW_LENSES = [
    "Bloat",
    "Duplication / reuse",
    "Supersession / orphans",
    "Functional issues",
    "Inefficiencies",
    "Security issues",
    "Design-language conformance",
    "Style/comments",
]

# Phrases that can only be left-overs of the pre-7-section storm numbering.
STALE_STORM_REFERENCES = (
    "5-section",
    "questions §5",
    "§5 (Open questions",
    "§5 Open questions",
    "lifted from §5",
)

# Phrases that can only be left-overs of the pre-parallel-batch stage loop.
STALE_SERIAL_REFERENCES = (
    "never in parallel",
    "(never parallel)",
)

# `{{TOKEN}}` appears in prose as a meta-placeholder, not a real template token.
GENERIC_TOKEN_NAMES = {"TOKEN"}
TEMPLATE_TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")

# The eight usage tokens, keyed by the tracker panel each pair must sit in
# (the `id="panel-<key>"` sections of templates/feature-tracker.html). Chip
# first, table second — the order render_tracker_html returns them in.
USAGE_TOKENS = {
    "brainstorming": ("{{BRAINSTORMING_USAGE_CHIP}}", "{{BRAINSTORMING_USAGE}}"),
    "design": ("{{DESIGN_USAGE_CHIP}}", "{{DESIGN_USAGE}}"),
    "plan": ("{{PLAN_USAGE_CHIP}}", "{{PLAN_USAGE}}"),
    "implementation": ("{{IMPLEMENTATION_USAGE_CHIP}}", "{{IMPLEMENTATION_USAGE}}"),
}

# Every feature-panel token. bug-tracker-render blanks all of them by name —
# it is the template's second consumer, and the one nothing in the bug
# workflow reminds you about. Twelve before the usage tokens, twenty after
# the stage ones, twenty-one with the Usage tab's.
FEATURE_PANEL_TOKENS = tuple(
    "{{%s_%s}}" % (prefix, suffix)
    for prefix in ("BRAINSTORMING", "DESIGN", "PLAN", "IMPLEMENTATION")
    for suffix in ("AT", "BULLETS", "DETAILS", "USAGE_CHIP", "USAGE")
) + ("{{CYCLE_USAGE}}",)


def all_skill_files():
    return sorted(SKILLS.glob("*/SKILL.md"))


class TestStormRubricTemplateAlignment:
    """The regression guard: storm_quality must judge the document feature-storm mandates."""

    def test_template_has_expected_seven_sections(self):
        assert storm_template_sections() == EXPECTED_STORM_SECTIONS

    def test_rubric_cites_only_existing_sections(self):
        cited = cited_sections(storm_quality_rubric())
        assert cited, "storm_quality rubric cites no template sections"
        assert cited <= set(storm_template_sections()), (
            "rubric cites sections missing from the storm template"
        )

    def test_rubric_covers_every_section(self):
        assert cited_sections(storm_quality_rubric()) == set(EXPECTED_STORM_SECTIONS)


class TestDesignRubricTemplateAlignment:
    """design_quality must judge the document feature-design mandates."""

    def test_template_has_expected_nine_sections(self):
        assert design_template_sections() == EXPECTED_DESIGN_SECTIONS

    def test_rubric_cites_only_existing_sections(self):
        cited = cited_sections(design_quality_rubric())
        assert cited, "design_quality rubric cites no template sections"
        assert cited <= set(design_template_sections()), (
            "rubric cites sections missing from the design template"
        )

    def test_rubric_covers_every_section(self):
        assert cited_sections(design_quality_rubric()) == set(EXPECTED_DESIGN_SECTIONS)


class TestPlanRubricTemplateAlignment:
    """plan_quality must judge the document feature-plan mandates.

    The plan template's sections are named, not numbered, so alignment is
    checked by verbatim title containment rather than §-number citation; the
    reverse check (rubric cites no nonexistent section) has no name-based
    analogue and is covered by review instead.
    """

    def test_template_has_expected_ten_sections(self):
        assert plan_template_sections() == EXPECTED_PLAN_SECTIONS

    def test_rubric_names_every_section(self):
        rubric = plan_quality_rubric()
        missing = [title for title in EXPECTED_PLAN_SECTIONS if title not in rubric]
        assert not missing, f"plan_quality rubric never names: {missing}"

    def test_rubric_names_the_per_stage_fields(self):
        rubric = plan_quality_rubric()
        missing = [field for field in PLAN_STAGE_FIELDS if field not in rubric]
        assert not missing, f"plan_quality rubric never names stage fields: {missing}"


class TestParallelStagesContract:
    """feature-plan schedules parallel batches; feature-implement runs them.

    The schedule is a plan section (judged by the rubric), the independence
    rule is a named list (mirrored at three sites), and the executor's side is
    a handful of git facts — detached worktrees, cherry-pick landing, cleanup
    on stop — that keep the plugin's no-branches / one-commit-per-stage rules
    intact while stages build concurrently.
    """

    PLAN = skill_text("feature-plan")
    IMPLEMENT = skill_text("feature-implement")
    LIST = skill_text("feature-list")

    @staticmethod
    def independence_tests(text: str) -> list[str]:
        """The named tests of feature-plan's independence rule, in order."""
        m = re.search(
            r"\*\*Independence rule\.\*\*.*?(?=\n\n(?![0-9]))", text, re.DOTALL
        )
        assert m, "feature-plan has no **Independence rule.** paragraph"
        return re.findall(r"^\d+\. \*\*(.+?)\*\* —", m.group(0), re.MULTILINE)

    def test_plan_names_the_independence_tests_in_order(self):
        assert self.independence_tests(self.PLAN) == EXPECTED_INDEPENDENCE_TESTS

    def test_independence_tests_are_mirrored_at_every_site(self):
        start, end = step_span(self.PLAN, 7)
        review = self.PLAN[start:end]
        assert "Schedule soundness" in review, "feature-plan Step 7 lacks a Schedule soundness bullet"
        istart, iend = step_span(self.IMPLEMENT, 5)
        prescan = self.IMPLEMENT[istart:iend]
        rubric = plan_quality_rubric()
        for site_name, site in (
            ("feature-plan Step 7", review),
            ("feature-implement Step 5", prescan),
            ("plan_quality rubric", rubric),
        ):
            missing = [t for t in EXPECTED_INDEPENDENCE_TESTS if t not in site]
            assert not missing, f"{site_name} never names independence tests: {missing}"

    def test_plan_template_carries_the_schedule(self):
        assert "Execution schedule" in plan_template_sections()
        assert "Execution schedule" in plan_quality_rubric()

    def test_schedule_never_reshapes_stages(self):
        constraints = self.PLAN[self.PLAN.index("## Constraints (non-negotiable)"):]
        assert re.search(r"never splits, merges,? or invents a stage", constraints), (
            "feature-plan constraints must forbid splitting or inventing stages for parallelism"
        )
        assert re.search(r"doubt[^.]*serial", constraints), (
            "feature-plan constraints must resolve independence doubt to serial"
        )

    def test_implement_worktrees_are_always_detached(self):
        adds = re.findall(r"git worktree add[^\n`]*", self.IMPLEMENT)
        assert adds, "feature-implement never creates a worktree"
        offenders = [a for a in adds if "--detach" not in a]
        assert not offenders, f"worktree add without --detach (creates a branch): {offenders}"

    def test_implement_lands_by_cherry_pick_in_stage_order(self):
        assert "git cherry-pick" in self.IMPLEMENT
        assert re.search(r"stage order", self.IMPLEMENT), (
            "feature-implement must state that batch commits land in stage order"
        )
        assert "git worktree prune" in self.IMPLEMENT
        assert "PROVISION" in self.IMPLEMENT, "Step 3 needs a PROVISION tooling slot"
        assert "never the harness's worktree option" in self.IMPLEMENT

    def test_implement_caps_concurrency_as_a_phrase(self):
        assert re.search(r"(?:up to|at most|max(?:imum)?) (?:4|four)", self.IMPLEMENT), (
            "the parallel-batch cap must be stated as a phrase, not a bare number"
        )

    def test_parallel_subagents_never_edit_the_plan(self):
        assert re.search(r"never edit the plan file", self.IMPLEMENT, re.IGNORECASE)

    def test_stop_path_removes_worktrees(self):
        start, end = step_span(self.IMPLEMENT, 6)
        assert "git worktree remove" in self.IMPLEMENT[start:end], (
            "Step 6 must remove worktrees on a stop"
        )

    def test_summary_reports_parallelism(self):
        start, end = step_span(self.IMPLEMENT, 10)
        assert "**Parallelism:**" in self.IMPLEMENT[start:end]

    def test_feature_list_no_longer_assumes_contiguous_stages(self):
        assert "resume at Stage <M+1>" not in self.LIST


class TestSelfReviewLensAlignment:
    """feature-implement's 5g lens set, and its shorthand mirrors, must agree.

    The lens list appears in full in Step 5g and in shorthand in the subagent
    contract's Discipline bullet, the Constraints section, the frontmatter
    description, and README.md — a lens added or removed in one place but not
    the others is exactly the drift these checks catch.
    """

    IMPLEMENT_SKILL = SKILLS / "feature-implement" / "SKILL.md"

    def test_5g_has_expected_lenses(self):
        text = self.IMPLEMENT_SKILL.read_text()
        assert "### 5g." in text and "### 5h." in text, "5g/5h headings missing"
        section = text.split("### 5g.")[1].split("### 5h.")[0]
        lenses = re.findall(r"^- \*\*(.+?)\*\* —", section, re.MULTILINE)
        assert lenses == EXPECTED_SELF_REVIEW_LENSES

    def mirror_sites(self):
        """The three shorthand mirrors of the 5g lens list, lower-cased, by name.

        The README no longer enumerates the lens list — the per-skill docs
        moved to the GitHub wiki (a separate repo this suite can't read).
        The wiki's Skills-Reference page mirrors these lenses; keep it
        aligned manually when the lens list changes.
        """
        lines = self.IMPLEMENT_SKILL.read_text().splitlines()
        sites = {
            "subagent-contract Discipline bullet": lambda l: l.startswith("- **Discipline**"),
            "Constraints self-review bullet": lambda l: "Self-review every stage before commit" in l,
            "frontmatter description": lambda l: l.startswith("description:"),
        }
        found = {}
        for name, matches in sites.items():
            line = next((l for l in lines if matches(l)), None)
            assert line, f"{name} not found"
            found[name] = line.lower()
        return found

    def test_mirror_sites_name_duplication(self):
        for name, line in self.mirror_sites().items():
            assert "duplicat" in line, f"{name}'s lens shorthand omits duplication"

    def test_mirror_sites_name_design_language_conformance(self):
        for name, line in self.mirror_sites().items():
            assert "design-language conformance" in line, (
                f"{name}'s lens shorthand omits design-language conformance"
            )


class TestFeatureListContract:
    """feature-list reports on the chain without being part of it.

    It reads two producer-owned artefacts — the stage `.md` filenames minted by
    feature-resolve and the tracker's per-stage `data-stage`/`data-state`
    attributes flipped by the four feature-* skills — so a rename on either side
    silently breaks the report. It is also strictly read-only: it must never
    acquire a write tool or call feature-resolve (which creates folders and
    seeds trackers) — the same reason evals-e2e-run globs by hand.
    """

    LIST_SKILL = SKILLS / "feature-list" / "SKILL.md"
    STAGE_SLUGS = ("storm", "design", "plan", "implement")

    def frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.LIST_SKILL.read_text(), re.DOTALL)
        assert m, "feature-list: missing frontmatter"
        return m.group(1)

    def allowed_tools(self):
        line = next(
            (
                l
                for l in self.frontmatter().splitlines()
                if l.startswith("allowed-tools:")
            ),
            None,
        )
        assert line, "feature-list: no allowed-tools in frontmatter"
        return line

    def test_is_user_invocable_and_documents_the_all_argument(self):
        frontmatter = self.frontmatter()
        assert re.search(r"^user-invocable:\s*true\s*$", frontmatter, re.MULTILINE)
        hint = re.search(r"^argument-hint:\s*(.+)$", frontmatter, re.MULTILINE)
        assert hint, "feature-list: no argument-hint"
        assert "all" in hint.group(1), "argument-hint never mentions the `all` argument"

    def test_is_read_only(self):
        allowed = self.allowed_tools()
        for tool in ("Write", "Edit", "NotebookEdit", "Skill", "Agent"):
            assert not re.search(rf"\b{tool}\b", allowed), (
                f"feature-list must stay read-only: {tool} in allowed-tools"
            )

    def test_does_not_delegate_to_feature_resolve_or_lessons_capture(self):
        text = self.LIST_SKILL.read_text()
        for line in text.splitlines():
            if line.lstrip().startswith(("- **Never", "- **Read-only", ">")):
                continue
            assert "Skill` tool" not in line, (
                "feature-list must not invoke other skills"
            )

    def test_stage_slugs_match_the_tracker_template(self):
        text = self.LIST_SKILL.read_text()
        template_text = (TEMPLATES / "feature-tracker.html").read_text()
        for slug in self.STAGE_SLUGS:
            assert f'data-stage="{slug}"' in template_text, (
                f"tracker template lost data-stage={slug!r}"
            )
            assert f'data-stage="{slug}"' in text, (
                f"feature-list never reads data-stage={slug!r}"
            )
        assert 'data-state="complete"' in text, (
            "feature-list never reads the tracker's complete state"
        )

    def test_stage_file_naming_matches_feature_resolve(self):
        pattern = "feature-<stage>-v<N>-<description>.md"
        resolver = (SKILLS / "feature-resolve" / "SKILL.md").read_text()
        assert pattern in resolver, "feature-resolve no longer states the stage-file pattern"
        assert pattern in self.LIST_SKILL.read_text(), (
            "feature-list must derive stage files from the same documented pattern"
        )


class TestFeatureMockupContract:
    """feature-mockup is an inline, model-only helper of feature-design.

    Its result block is a machine-read contract: feature-design parses the keys
    and folds them into the design document, so a key renamed on one side
    silently drops UI decisions. It is also deliberately *not* a chain skill —
    it takes its pathing as input rather than calling feature-resolve (which
    would allocate folders), and its reflection belongs to feature-design's own
    lessons step, so it holds no `Skill` tool at all.
    """

    MOCKUP_SKILL = SKILLS / "feature-mockup" / "SKILL.md"
    RESULT_KEYS = (
        "status",
        "kind",
        "mockup_dir",
        "chosen_mockup",
        "chosen_option",
        "artifact_urls",
        "alternatives",
        "design_language",
        "language_deltas",
        "decisions",
        "open_ui_questions",
        "notes",
    )
    # Keys feature-design must consume when it folds the mockup into the design.
    CONSUMED_KEYS = ("status", "chosen_mockup", "chosen_option", "artifact_urls",
                     "alternatives", "decisions", "open_ui_questions",
                     "design_language", "language_deltas")
    # The three page shapes a decision set can take. One page holding several
    # options, or several pages holding one each — never a mix, so the user is
    # never offered live choices on two pages that could contradict each other.
    PAGE_SHAPES = ("review", "compare", "pick")
    INPUT_SLOTS = ("feature_folder=", "version=", "feature=", "references=")
    # The named skip conditions of feature-design's fire/skip rule. A mockup is
    # not free — it costs the user a round of attention — so the decision must
    # be a rule with named exits, not one prose sentence a run can reinterpret.
    SKIP_CONDITIONS = (
        "No user-visible surface",
        "Appearance already settled",
        "Mechanical delta",
        "User declined",
    )

    def frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.MOCKUP_SKILL.read_text(), re.DOTALL)
        assert m, "feature-mockup: missing frontmatter"
        return m.group(1)

    def test_is_model_only(self):
        frontmatter = self.frontmatter()
        assert re.search(r"^user-invocable:\s*false\s*$", frontmatter, re.MULTILINE), (
            "feature-mockup must not be user-invocable — it is a helper of feature-design"
        )
        assert not re.search(
            r"^disable-model-invocation:\s*true\s*$", frontmatter, re.MULTILINE
        ), "feature-mockup must stay model-invocable"

    def test_cannot_invoke_other_skills(self):
        allowed = next(
            (
                l
                for l in self.frontmatter().splitlines()
                if l.startswith("allowed-tools:")
            ),
            None,
        )
        assert allowed, "feature-mockup: no allowed-tools in frontmatter"
        for tool in ("Skill", "Agent"):
            assert not re.search(rf"\b{tool}\b", allowed), (
                f"feature-mockup must not delegate to other skills: {tool} in allowed-tools"
            )

    def test_result_block_declares_every_key(self):
        text = self.MOCKUP_SKILL.read_text()
        assert "feature-mockup result" in text, "result block header missing"
        for key in self.RESULT_KEYS:
            assert f"{key}: <" in text, f"result block never declares {key!r}"

    def test_writes_only_under_the_feature_folder(self):
        text = self.MOCKUP_SKILL.read_text()
        assert "<feature_folder>/mockups/" in text, (
            "feature-mockup must document its output directory as <feature_folder>/mockups/"
        )
        assert "feature-resolve" in text, (
            "feature-mockup must state that it never calls feature-resolve"
        )

    def test_does_not_end_its_turn_on_success(self):
        # Same inline-helper invariant feature-resolve and lessons-capture carry:
        # the Skill tool loads this into the caller's own turn.
        assert "do not end your turn" in self.MOCKUP_SKILL.read_text().lower(), (
            "feature-mockup: missing the inline do-not-end-your-turn guard"
        )

    def test_feature_design_invokes_it_with_the_documented_slots(self):
        design = DESIGN_SKILL.read_text()
        assert "feature-mockup" in design, "feature-design never invokes feature-mockup"
        for slot in self.INPUT_SLOTS:
            assert slot in design, f"feature-design never passes {slot!r}"
            assert slot in self.MOCKUP_SKILL.read_text(), (
                f"feature-mockup never documents the {slot!r} input slot"
            )

    def test_feature_design_consumes_the_result_keys(self):
        design = DESIGN_SKILL.read_text()
        for key in self.CONSUMED_KEYS:
            assert f"`{key}`" in design, (
                f"feature-design never reads the result block's {key!r}"
            )

    def test_feature_design_names_every_skip_condition(self):
        design = DESIGN_SKILL.read_text()
        for condition in self.SKIP_CONDITIONS:
            assert condition in design, (
                f"feature-design's fire/skip rule never names {condition!r}"
            )

    def test_step_4_does_not_close_appearance_decisions(self):
        # The failure this guards: Step 4 runs before Step 5 and is told to close
        # *every* material ambiguity (including a storm §7 full of UI questions).
        # Without a carve-out, a UI-heavy feature arrives at 5a with its
        # appearance "already settled" by answers this skill itself harvested —
        # so the more visual unknowns a feature has, the more likely the mockup
        # is skipped. The rule must invert back.
        design = DESIGN_SKILL.read_text()
        step_4 = design.split("## Step 4 —")[1].split("## Step 5 —")[0]
        assert re.search(r"appearance", step_4, re.I), (
            "feature-design Step 4 has no appearance carve-out — visual decisions "
            "closed here silently license the Step 5a 'Appearance already settled' skip"
        )
        assert "Step 5" in step_4, (
            "feature-design Step 4 must route appearance decisions to Step 5"
        )

    def test_step_5a_excludes_own_clarification_answers(self):
        design = DESIGN_SKILL.read_text()
        step_5 = design.split("## Step 5 —")[1].split("## Step 6 —")[0]
        assert re.search(r"Step 4.{0,200}(do not|never|does not) settle", step_5, re.S | re.I), (
            "feature-design 5a must state that its own Step 4 answers do not "
            "settle appearance — otherwise the skip exit swallows the fire case"
        )

    def test_step_5a_has_a_positive_fire_trip_wire(self):
        design = DESIGN_SKILL.read_text()
        step_5 = design.split("## Step 5 —")[1].split("## Step 6 —")[0]
        assert re.search(r"trip-wire", step_5, re.I), (
            "feature-design 5a has only skip exits and no condition that forces a "
            "fire; the rule needs one so UI-heavy features cannot be reasoned out of it"
        )

    def test_step_5_is_listed_as_load_bearing(self):
        # The intro used to state a *different* rule from 5a ("skipped only when
        # it genuinely has none"), and left Step 5 out of the do-not-skip list.
        intro = DESIGN_SKILL.read_text().split("## Step 0")[0]
        assert re.search(r"Step 5 \(mockup", intro), (
            "feature-design intro must name Step 5 among the load-bearing steps"
        )
        assert "skipped only when it genuinely has none" not in intro, (
            "feature-design intro restates a looser rule than Step 5a's four named exits"
        )

    def test_publishes_each_mockup_as_an_artifact(self):
        # A file:// path is a bad review surface: the user has to leave the
        # conversation, find the file, and open it, and it cannot be shared.
        # The page is published as a Claude Artifact so the round-trip is a
        # click on a link in the same conversation.
        text = self.MOCKUP_SKILL.read_text()
        allowed = next(
            l for l in self.frontmatter().splitlines() if l.startswith("allowed-tools:")
        )
        assert re.search(r"\bArtifact\b", allowed), (
            "feature-mockup cannot publish mockups: Artifact missing from allowed-tools"
        )
        assert re.search(r"publish.{0,120}artifact", text, re.S | re.I), (
            "feature-mockup never instructs publishing the mockup as an artifact"
        )

    def test_artifact_publishing_degrades_to_the_local_file(self):
        # The Artifact tool is not present in every session. Publishing is the
        # preferred presentation, never a precondition — a session without it
        # must still get its mockup, presented as a local path.
        text = self.MOCKUP_SKILL.read_text()
        assert re.search(
            r"(Artifact tool is (not|un)available|artifact.{0,80}not available|"
            r"cannot publish|publishing fails)",
            text,
            re.I,
        ), "feature-mockup never states the fallback when publishing is unavailable"
        assert re.search(r"fall back.{0,160}(local|file)", text, re.S | re.I), (
            "feature-mockup never falls back to the local mockup file"
        )

    def test_the_mockup_file_remains_the_source_of_record(self):
        # Publishing must not turn into "write it to a scratch dir and host it":
        # the design links the accepted page by relative path, and
        # /feature-plan and /feature-implement read the design, which cites it.
        text = self.MOCKUP_SKILL.read_text()
        assert "mockup-v<N>-<name>.html" in text, (
            "feature-mockup no longer documents its on-disk filename convention"
        )
        assert re.search(
            r"<feature_folder>/mockups/.{0,400}(source|record|committed|repo)",
            text,
            re.S | re.I,
        ), (
            "feature-mockup must keep the file under <feature_folder>/mockups/ as "
            "the source of record, with the artifact as its published view"
        )

    def test_republishing_a_revision_keeps_the_same_url(self):
        # Revisions overwrite the same file; the Artifact contract makes that a
        # redeploy to the same URL. A run that publishes a fresh artifact per
        # round invalidates the link the user is comparing against.
        text = self.MOCKUP_SKILL.read_text()
        assert re.search(r"same (file path|URL).{0,200}(redeploy|republish|same URL)", text, re.S | re.I) or \
            re.search(r"(redeploy|republish).{0,200}same (file path|URL)", text, re.S | re.I), (
            "feature-mockup never states that re-publishing the same file path "
            "updates the same artifact URL"
        )

    def allowed_tools(self):
        return next(
            l for l in self.frontmatter().splitlines() if l.startswith("allowed-tools:")
        )

    def test_collects_the_choice_on_the_published_page(self):
        # The user answers on the page: a feedback bar injected by the plugin's
        # script posts a comment and sends it to Claude, which wakes the session.
        text = self.MOCKUP_SKILL.read_text()
        allowed = self.allowed_tools()
        for tool in ("ArtifactComments", r"Bash\(python3 \*\)"):
            assert re.search(tool, allowed), f"feature-mockup: {tool} missing from allowed-tools"
        assert "scripts/mockup_feedback.py" in text, (
            "feature-mockup must inject the feedback bar with scripts/mockup_feedback.py, "
            "never hand-write it"
        )
        assert re.search(r'capabilities.{0,80}"comments"', text, re.S), (
            "feature-mockup never declares the comments capability when publishing"
        )

    def test_one_decision_set_per_round(self):
        text = self.MOCKUP_SKILL.read_text()
        assert re.search(r"one decision set", text, re.I), (
            "feature-mockup never states the one-decision-set-per-round rule"
        )
        for shape in self.PAGE_SHAPES:
            assert f"`{shape}`" in text, f"feature-mockup never names the {shape!r} page shape"

    def test_the_wait_is_the_only_turn_end_on_the_success_path(self):
        # Waiting for a pick on the page means ending the turn; the woken turn
        # resumes the run. Everywhere else the inline guard still holds.
        text = self.MOCKUP_SKILL.read_text()
        assert "feature-mockup waiting" in text, "the waiting marker line is undocumented"
        assert re.search(r"sanctioned pause", text, re.I), (
            "feature-mockup must name the page-channel wait as its one sanctioned pause"
        )
        design = DESIGN_SKILL.read_text()
        step_5 = design.split("## Step 5 —")[1].split("## Step 6 —")[0]
        assert re.search(r"pause", step_5, re.I), (
            "feature-design Step 5 must expect the mockup to pause between rounds"
        )

    def test_falls_back_to_ask_user_question_without_an_armed_watch(self):
        text = self.MOCKUP_SKILL.read_text()
        assert re.search(r"\bAskUserQuestion\b", self.allowed_tools())
        assert re.search(r"auto-replies armed", text), (
            "feature-mockup must gate the page channel on an armed watch"
        )
        assert re.search(r"fallback.{0,300}AskUserQuestion", text, re.S | re.I), (
            "feature-mockup never falls back to AskUserQuestion when the page channel is down"
        )

    def test_stops_its_watches_once_decided(self):
        # A watch left armed would wake a later, unrelated turn with a comment
        # on a mockup that was settled long ago.
        text = self.MOCKUP_SKILL.read_text()
        assert re.search(r"stop.{0,80}watch", text, re.S | re.I), (
            "feature-mockup never stops the watches it armed"
        )

    def test_feature_design_loads_artifact_capabilities(self):
        # The Artifact tool requires artifact-capabilities before a page declares
        # capabilities; feature-mockup has no Skill tool, so its caller loads it.
        assert "artifact-capabilities" in DESIGN_SKILL.read_text()

    def test_supplied_references_outrank_the_grounded_digest(self):
        # A user-supplied screenshot / design link / exact spec is the strongest
        # evidence of what they want; the mockup must not quietly override it.
        text = self.MOCKUP_SKILL.read_text()
        assert "references=" in text, "feature-mockup: references= slot undocumented"
        assert re.search(r"references.{0,200}(precedence|outrank)", text, re.S | re.I), (
            "feature-mockup never states that supplied references take precedence"
        )


class TestC4DiagramContract:
    """diagram-c4-update renders templates/c4-diagram.html by token substitution.

    It is a stylistic sibling of diagram-update but deliberately not a scoping
    one: diagram-update refuses outside this repo (manifest name "dev"), while
    this skill must run in a plugin repo, a conventional software repo, or a
    repo that is only architecture documents. The tests below pin the halves
    that drift silently — the token contract in both directions, the grid
    constants shared between prose and CSS, the reciprocal links, and the C4
    notation rules that make the output a legal C4 diagram rather than a
    picture of boxes.
    """

    # Column/row pitch and box size. Layout correctness rests on these agreeing
    # between the SKILL.md that authors coordinates and the CSS that renders
    # them; a silent divergence produces overlapping boxes on every diagram.
    GRID_PROPS = ("--c4-col-pitch", "--c4-row-pitch", "--c4-box-w", "--c4-box-h")

    def skill_text(self):
        assert C4_SKILL.exists(), "skills/diagram-c4-update/SKILL.md is missing"
        return C4_SKILL.read_text()

    def template_text(self):
        assert C4_TEMPLATE.exists(), "templates/c4-diagram.html is missing"
        return C4_TEMPLATE.read_text()

    def test_token_contract_holds_both_ways(self):
        # test_skill_tokens_exist_in_templates only checks skill -> template.
        # A token left in the template with no skill authoring it renders as a
        # literal `{{...}}` on the page, so check the reverse too.
        skill_tokens = set(TEMPLATE_TOKEN_RE.findall(self.skill_text()))
        template_tokens = set(
            TEMPLATE_TOKEN_RE.findall(self.template_text())
        )
        assert template_tokens, "c4-diagram.html defines no tokens"
        assert template_tokens - skill_tokens == set(), (
            "tokens in c4-diagram.html that diagram-c4-update never authors: "
            f"{sorted(template_tokens - skill_tokens)}"
        )
        assert skill_tokens - template_tokens == set(), (
            "tokens diagram-c4-update authors that c4-diagram.html lacks: "
            f"{sorted(skill_tokens - template_tokens)}"
        )

    def test_grid_constants_agree(self):
        template, skill = self.template_text(), self.skill_text()
        for prop in self.GRID_PROPS:
            m = re.search(rf"{prop}:\s*(\d+)px", template)
            assert m, f"c4-diagram.html: CSS custom property {prop} not found"
            assert m.group(1) in skill, (
                f"{prop} is {m.group(1)}px in the template but that number does "
                "not appear in the SKILL.md grid contract"
            )

    def test_grid_geometry_is_consistent(self):
        # Non-overlap is meant to be a theorem, not a hope: every box is
        # exactly one cell, so distinct cells give disjoint rectangles only if
        # the pitch exceeds the box. The boundary chrome then has to fit in the
        # leftover gutter, or a dashed boundary border collides with the
        # neighbouring box it is supposed to sit beside.
        template = self.template_text()

        def px(prop):
            m = re.search(rf"{prop}:\s*(\d+)px", template)
            assert m, f"c4-diagram.html: {prop} not found"
            return int(m.group(1))

        col_pitch, row_pitch = px("--c4-col-pitch"), px("--c4-row-pitch")
        box_w, box_h = px("--c4-box-w"), px("--c4-box-h")
        pad, pad_nested = px("--c4-bpad"), px("--c4-bpad-nested")
        label_h = px("--c4-blabel")

        assert col_pitch > box_w, f"column pitch {col_pitch} must exceed box width {box_w}"
        assert row_pitch > box_h, f"row pitch {row_pitch} must exceed box height {box_h}"

        col_gap, row_gap = col_pitch - box_w, row_pitch - box_h
        assert pad <= col_gap / 2 - 1, (
            f"boundary padding {pad}px does not fit the {col_gap}px column gutter — "
            "two side-by-side boundaries would overlap"
        )
        assert pad + label_h <= row_gap / 2 - 1, (
            f"boundary padding + label ({pad + label_h}px) does not fit the "
            f"{row_gap}px row gutter — the label would sit on the box above"
        )
        assert pad_nested < pad, (
            "nested boundary padding must be smaller than the outer padding, "
            "or the two rings render on top of each other"
        )

    def test_edge_resting_behaviour_is_per_view(self):
        # Two modes, chosen by the level. Landscape, context and container
        # views draw every edge at rest and fade the unpicked ones back — they
        # are small enough that the whole web reads at a glance. Component
        # views draw nothing until a box is picked: a container with twenty
        # peers can carry fifty relationships, which no amount of fading
        # rescues.
        template = self.template_text()

        base = re.search(r"#wires path \{([^}]*)\}", template)
        assert base, "c4-diagram.html: #wires path base rule not found"
        rest = re.search(r"opacity:\s*([\d.]+)", base.group(1))
        assert rest and float(rest.group(1)) > 0, (
            "ambient mode must draw edges at rest — container and component "
            "views show their relationships"
        )
        for cls in ("hl", "dm"):
            assert f"#wires path.{cls}" in template, f"missing #wires path.{cls}"

        # The quiet mode is scoped to a stage attribute, never global.
        quiet = re.findall(r'#stage\[data-edges="hidden"\][^{]*\{([^}]*)\}', template)
        assert quiet, 'c4-diagram.html: no #stage[data-edges="hidden"] rules'
        assert any(re.search(r"opacity:\s*0\s*[;}]", q) for q in quiet), (
            "quiet mode must zero the resting edges"
        )
        assert any(re.search(r"opacity:\s*1\s*[;}]", q) for q in quiet), (
            "quiet mode must still reveal the picked box's edges"
        )
        assert re.search(
            r'stage\.dataset\.edges = \w+ \? "hidden" : "ambient"', template), (
            "the engine must select the mode from the view kind"
        )
        assert re.search(r'const quiet = view\.kind === "component"', template), (
            "quiet mode must be chosen by view kind — the component board is "
            "the dense one; higher views show their edges at rest"
        )
        # Keyboard users must get the same reveal as pointer users.
        for evt in ('"mouseenter"', '"mouseleave"', '"focus"', '"blur"'):
            assert f"addEventListener({evt}, () => setHover(" in template, (
                f"c4-diagram.html: {evt} does not drive setHover"
            )

    def test_arrows_stand_off_the_boxes(self):
        # An arrowhead touching or piercing a box reads as a rendering fault.
        # Three things have to hold together: the endpoints are inset by a
        # gap, the marker's reference point is the arrow TIP (so the tip does
        # not overshoot by one stroke-width, which would grow when an edge is
        # highlighted), and a scope ring — painted outside offsetWidth, so
        # invisible to the geometry — is added to the gap.
        template = self.template_text()

        assert re.search(r"--c4-edge-gap:\s*\d+px", template), "no --c4-edge-gap"
        assert re.search(r"--c4-scope-ring:\s*\d+px", template), "no --c4-scope-ring"
        assert "var(--c4-scope-ring)" in template, (
            "the scope ring width must come from the variable, or the gap "
            "silently stops matching the ring it compensates for"
        )
        markers = re.findall(r"<marker\b[^>]*>", template, re.S)
        assert markers, "c4-diagram.html: arrow markers not found"
        for m in markers:
            assert 'refX="0"' in m, (
                "marker refX must be 0 so the arrowhead's BASE sits on the path "
                "end — anything else draws the line through the head to its tip"
            )
            assert 'markerUnits="userSpaceOnUse"' in m, (
                "arrowheads must be sized in px, not stroke-widths, or they "
                "grow when an edge is highlighted and eat the standoff"
            )
        # The head extends forward from the path end, so the receiving end has
        # to back off by its length on top of the gap.
        assert re.search(r'const ARROW = parseFloat\(\s*document\.getElementById\("m-sync"\)'
                         r'\.getAttribute\("markerWidth"\)\)', template), (
            "arrow length must be read off the marker, not restated in the JS"
        )
        assert "function edgeGap(" in template, "no per-endpoint gap helper"
        assert re.search(r"const ga = edgeGap\(r\.sourceId\), "
                         r"gb = edgeGap\(r\.destinationId\) \+ ARROW", template), (
            "the destination endpoint must also back off by the arrow length"
        )
        for axis in ("x1", "x2", "y1", "y2"):
            assert re.search(rf"{axis} = dir > 0 \? .*g[ab].*: .*g[ab]", template), (
                f"{axis} is not offset by an endpoint gap"
            )
        assert not re.search(r"\.el:hover \{[^}]*transform:", template), (
            "a hover transform moves the box but not its edges, which are laid "
            "out from offsetTop/offsetLeft — the gap would shift on hover"
        )

    def test_runs_in_any_repo(self):
        # The whole point of this skill versus diagram-update. Copy-paste from
        # the sibling would silently import a refusal that breaks every repo
        # except this one.
        skill = self.skill_text()
        assert "only runs inside the dev-skills" not in skill, (
            "diagram-c4-update must not carry diagram-update's repo refusal"
        )
        assert re.search(r"any repo|any project|software repo", skill, re.I), (
            "diagram-c4-update never states that it runs outside this repo"
        )

    def test_c4_notation_rules_are_enforced(self):
        # docs/c4-model.md 8 and 9: these are what separate a C4 diagram from
        # an unlabelled box drawing, and they are the skill's job to guarantee.
        skill = self.skill_text().lower()
        for rule, needle in (
            ("a mandatory legend", "legend"),
            ("per-element technology", "technology"),
            ("no bare 'Uses' relationship labels", '"uses"'),
            ("unidirectional relationships", "unidirectional"),
        ):
            assert needle in skill, f"diagram-c4-update never mentions {rule}"

    def test_reciprocal_links_declared_on_both_sides(self):
        # Two links pointing opposite ways, each resolved from the filesystem
        # so neither skill has to know the other exists.
        for token, skill_file, template in (
            ("C4_WORKFLOW_LINK", C4_SKILL, C4_TEMPLATE),
            ("WORKFLOW_C4_LINK", WORKFLOW_SKILL, WORKFLOW_TEMPLATE),
        ):
            assert f"{{{{{token}}}}}" in template.read_text(), (
                f"{template.name}: {{{{{token}}}}} missing"
            )
            assert f"{{{{{token}}}}}" in skill_file.read_text(), (
                f"{skill_file.parent.name}: {{{{{token}}}}} undocumented"
            )

    def test_frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.skill_text(), re.DOTALL)
        assert m, "diagram-c4-update: missing frontmatter"
        frontmatter = m.group(1)
        assert re.search(r"^user-invocable:\s*true\s*$", frontmatter, re.MULTILINE), (
            "diagram-c4-update must be user-invocable"
        )
        # Skills run on the user's current session model/effort; hardcoded pins
        # are a plugin-wide invariant violation (CLAUDE.md).
        for pin in ("model", "effort"):
            assert not re.search(rf"^{pin}:", frontmatter, re.MULTILINE), (
                f"diagram-c4-update pins {pin} in frontmatter"
            )

    def test_template_is_self_contained(self):
        # The rendered page must work offline from file:// — no CDN, no fonts,
        # no remote images.
        offenders = re.findall(
            r'(?:src|href)="(https?://[^"]+)"', self.template_text()
        )
        assert not offenders, f"c4-diagram.html references external hosts: {offenders}"

    def test_does_not_call_lessons_capture(self):
        # Same reasoning as diagram-update and bug-submit: a rendering skill's
        # reflection overhead is not worth it. Checked structurally rather than
        # by absence of the string — the SKILL.md *documents* the decision, and
        # that sentence is worth keeping. Without the Skill tool it cannot
        # invoke another skill at all, the feature-mockup precedent.
        skill = self.skill_text()
        m = re.match(r"---\n(.*?)\n---\n", skill, re.DOTALL)
        tools = re.search(r"^allowed-tools:\s*(.+)$", m.group(1), re.MULTILINE)
        assert tools, "diagram-c4-update: no allowed-tools line"
        assert not re.search(r"\bSkill\b", tools.group(1)), (
            "diagram-c4-update holds the Skill tool, so it could invoke "
            "lessons-capture; drop the tool or revisit the decision"
        )
        assert re.search(r"does \*\*not\*\* call `lessons-capture`", skill), (
            "diagram-c4-update should state that it does not call lessons-capture"
        )


class TestSetHerdrLabelContract:
    """set-herdr-label is a model-only side-effect helper, not a chain skill.

    Its contract has two halves that both break silently if edited casually.
    The *plugin* half: model-only, writes nothing, no lessons-capture, no
    Step 0 gate (it is invoked by the model mid-turn, so a gate would defeat
    the point). The *herdr CLI* half: names are validated server-side against
    ``^[a-z][a-z0-9_-]{0,31}$``, and neither ``""`` nor ``"-"`` passes that
    check — ``--clear`` is the only way to unset a name. A well-meaning edit
    that "simplifies" the empty case back to passing an empty string produces
    a skill that fails every time it is asked to clear a label.
    """

    def skill_text(self):
        return LABEL_SKILL.read_text()

    def test_skill_exists(self):
        assert LABEL_SKILL.exists(), "skills/set-herdr-label/SKILL.md is missing"

    def test_is_model_only(self):
        frontmatter = re.match(r"---\n(.*?)\n---\n", self.skill_text(), re.DOTALL)
        assert frontmatter, "set-herdr-label: missing frontmatter"
        frontmatter = frontmatter.group(1)
        assert re.search(r"^user-invocable:\s*false\s*$", frontmatter, re.MULTILINE), (
            "set-herdr-label must not be user-invocable"
        )
        for pin in ("model", "effort"):
            assert not re.search(rf"^{pin}:", frontmatter, re.MULTILINE), (
                f"set-herdr-label pins {pin} in frontmatter"
            )

    def test_writes_nothing_and_cannot_invoke_other_skills(self):
        # It renames a pane and nothing else: no file writes, and without the
        # Skill tool it cannot reach lessons-capture (the feature-mockup
        # precedent). allowed-tools is the structural guard.
        m = re.match(r"---\n(.*?)\n---\n", self.skill_text(), re.DOTALL)
        tools = re.search(r"^allowed-tools:\s*(.+)$", m.group(1), re.MULTILINE)
        assert tools, "set-herdr-label: no allowed-tools line"
        for forbidden in ("Skill", "Write", "Edit", "AskUserQuestion"):
            assert not re.search(rf"\b{forbidden}\b", tools.group(1)), (
                f"set-herdr-label must not hold the {forbidden} tool"
            )

    def test_gates_on_herdr_env(self):
        skill = self.skill_text()
        assert "HERDR_ENV" in skill, "set-herdr-label never checks HERDR_ENV"
        assert re.search(r'HERDR_ENV[^\n]*!=[^\n]*"1"', skill), (
            "set-herdr-label must skip unless HERDR_ENV is exactly 1"
        )

    def test_targets_the_current_pane_by_env(self):
        # The target is the pane this session runs in, read from the
        # environment — never guessed by matching cwd against `herdr agent
        # list`, which would rename someone else's pane on a cwd collision.
        skill = self.skill_text()
        assert "HERDR_PANE_ID" in skill, (
            "set-herdr-label must target $HERDR_PANE_ID"
        )
        # Checked as a documented prohibition rather than absence of the
        # string — `allowed-tools: Bash(herdr *)` permits `herdr agent list`,
        # so prose is the only guard, and that sentence is worth keeping (the
        # diagram-c4-update precedent).
        assert re.search(r"never call `herdr agent list`", skill), (
            "set-herdr-label must forbid discovering its target via "
            "`herdr agent list` — a cwd match renames the wrong agent"
        )

    def test_empty_label_clears_rather_than_sending_an_empty_name(self):
        skill = self.skill_text()
        assert "--clear" in skill, (
            "set-herdr-label must use `herdr agent rename --clear` for the "
            "empty case; herdr rejects both an empty name and '-'"
        )

    def test_documents_the_name_charset_constraint(self):
        # herdr validates names server-side; the skill must normalise before
        # calling, or every label with a space or capital fails.
        skill = self.skill_text()
        assert "a-z0-9_-" in skill, (
            "set-herdr-label must document herdr's accepted name charset"
        )
        assert "32" in skill, (
            "set-herdr-label must document herdr's 32-character name limit"
        )

    def test_is_silent_on_skip(self):
        skill = self.skill_text()
        assert re.search(r"\bsilent|\bquiet|no output", skill, re.IGNORECASE), (
            "set-herdr-label must document that skipping is silent"
        )


class TestSessionControlContract:
    """session-control is the model-only helper behind chain session control.

    It reads the user's declarations, compares the session with a stage
    profile, and relaunches or hands over through one tool the user names.
    The repo stays harness-neutral: no skill file names the plugin that
    supplies the tool, or its acknowledgement prefix. Its result block is
    machine-read by the four chain skills, and the `next:` values each mode
    may return are the whole of that contract.
    """

    SKILL = SKILLS / "session-control" / "SKILL.md"
    RESULT_KEYS = ["mode", "next", "session", "notes"]
    NEXT_VALUES = ("continue", "end-turn", "offer", "inline", "stop")
    ENSURE_NEXT = ("continue", "end-turn")
    HANDOVER_NEXT = ("end-turn", "offer", "inline", "stop")
    # The cc plugin's tool and acknowledgement prefix live in the user's
    # extras file and the brief, never in skill text.
    PLUGIN_STRINGS = ("mcp__cc__", "cc:cc-", "cc:switch-model", "cc:set-effort", "cc:clear-and-run", "cc: queued")

    def text(self):
        return self.SKILL.read_text()

    def frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.text(), re.DOTALL)
        assert m, "session-control: missing frontmatter"
        return m.group(1)

    def test_is_internal_and_model_invocable(self):
        frontmatter = self.frontmatter()
        assert re.search(r"^user-invocable:\s*false\s*$", frontmatter, re.MULTILINE), (
            "session-control must not be user-invocable — the chain skills call it"
        )
        assert not re.search(
            r"^disable-model-invocation:\s*true\s*$", frontmatter, re.MULTILINE
        ), "session-control must stay model-invocable"
        for pin in ("model", "effort"):
            assert not re.search(rf"^{pin}:", frontmatter, re.MULTILINE), (
                f"session-control pins {pin} in frontmatter"
            )

    def test_holds_no_skill_tool(self):
        tools = re.search(r"^allowed-tools:\s*(.+)$", self.frontmatter(), re.MULTILINE)
        assert tools, "session-control: no allowed-tools line"
        tools = tools.group(1)
        for needed in ("Read", "AskUserQuestion", "ToolSearch"):
            assert re.search(rf"\b{needed}\b", tools), (
                f"session-control must hold {needed}"
            )
        for forbidden in ("Skill", "Agent", "Write", "Edit"):
            assert not re.search(rf"\b{forbidden}\b", tools), (
                f"session-control must not hold the {forbidden} tool"
            )
        assert not re.search(r"\bBash\b(?!\()", tools), (
            "session-control must hold only scoped Bash patterns"
        )

    def test_names_no_plugin(self):
        files = set(all_skill_files()) | {self.SKILL}
        offenders = [
            f"{path.relative_to(REPO)}: {s!r}"
            for path in sorted(files)
            for s in self.PLUGIN_STRINGS
            if s in path.read_text()
        ]
        assert not offenders, "skill text names a harness plugin:\n" + "\n".join(offenders)

    def test_documents_the_three_declaration_kinds(self):
        text = self.text()
        for phrase in (
            "Session control: relaunch with the tool",
            "ask before switching",
            "switch without asking",
            "Handover: automatic",
            "Handover: ask",
        ):
            assert phrase in text, f"session-control never documents {phrase!r}"

    def test_documents_its_inputs(self):
        text = self.text()
        for form in (
            "ensure <slug>",
            "handover from=<slug>, to=<slug>, version=<N>, "
            "hold=<none|deviations|briefs|briefs-joint>",
        ):
            assert form in text, f"session-control never documents the input {form!r}"

    def test_result_block_declares_every_key(self):
        block = next(
            (b for b in fenced_blocks(self.text())
             if b.startswith("session-control result\n---\n")),
            None,
        )
        assert block, "session-control: no fenced `session-control result` block"
        keys = re.findall(r"^([a-z_]+):", block, re.MULTILINE)
        assert keys == self.RESULT_KEYS, f"result block keys are {keys}"
        assert f"next: <{' | '.join(self.NEXT_VALUES)}>" in block, (
            "the result block's next: line must list all five values"
        )

    def test_ensure_returns_only_continue_or_end_turn(self):
        text = self.text()
        start, end = step_span(text, 2)
        step = text[start:end]
        for value in self.NEXT_VALUES:
            named = f"next: {value}" in step
            assert named == (value in self.ENSURE_NEXT), (
                f"Step 2 (ensure) {'omits' if not named else 'returns'} next: {value}"
            )

    def test_handover_returns_its_four_values(self):
        text = self.text()
        start, end = step_span(text, 3)
        step = text[start:end]
        for value in self.HANDOVER_NEXT:
            assert f"next: {value}" in step, f"Step 3 (handover) never returns next: {value}"

    def test_turn_ends_only_on_acknowledgement(self):
        text = self.text().lower()
        assert "do not end your turn" in text, (
            "session-control: missing the inline do-not-end-your-turn guard"
        )
        assert "acknowledg" in text, (
            "session-control must end the turn only on an acknowledged call"
        )

    # --- The chain side: entry tokens and the end of a stage -------------

    CHAINING = {
        "feature-storm": "feature-design",
        "feature-design": "feature-plan",
        "feature-plan": "feature-implement",
    }
    CYCLE_CALL = "cycle feature_version=<version>, tracker_file=<tracker_file>"
    CONTROL_RE = r"^\*\*Control tokens\.\*\*.*$"
    HANDOVER_RE = r"^\*\*Hand over, or offer\.\*\*.*$"

    def final_step(self, text):
        last = max(int(n) for n in re.findall(r"^## Step (\d+) —", text, re.MULTILINE))
        return step_span(text, last)

    def test_step_0_names_the_plugin_qualified_tag(self):
        # A relaunched or handed-over stage arrives as `/dev:<slug>`, which the
        # bare tag alone would not recognise as an opt-in.
        for slug in FEATURE_SKILLS:
            text = skill_text(slug)
            start, end = step_span(text, 0)
            for tag in (f"<command-name>/{slug}</command-name>",
                        f"<command-name>/<plugin>:{slug}</command-name>"):
                assert tag in text[start:end], f"{slug}: Step 0 never names {tag}"

    def test_control_tokens_are_stripped_first(self):
        seen = set()
        for slug in FEATURE_SKILLS:
            text = skill_text(slug)
            start, end = step_span(text, 1)
            block = re.search(self.CONTROL_RE, text[start:end], re.MULTILINE)
            assert block, f"{slug}: Step 1 has no **Control tokens.** paragraph"
            for phrase in ("[solo] [v<N>] [from=<slug>]", "`solo`", "`from=<slug>`",
                           "Solo run: this stage will not hand over."):
                assert phrase in block.group(0), f"{slug}: Control tokens never names {phrase!r}"
            parse = text.index("Parse `$ARGUMENTS`", start)
            assert start + block.start() < parse < end, (
                f"{slug}: control tokens are not stripped before the argument parsing"
            )
            seen.add(block.group(0).replace(slug, "<slug>"))
        assert len(seen) == 1, "the Control tokens paragraph has drifted between skills"

    def test_solo_ends_the_chain_with_the_cycle(self):
        for slug in self.CHAINING:
            text = skill_text(slug)
            start, end = self.final_step(text)
            block = re.search(self.HANDOVER_RE, text[start:end], re.MULTILINE)
            assert block, f"{slug}: no **Hand over, or offer.** paragraph in the final step"
            at = start + block.start()
            report = re.search(r"^\*\*Report the run usage\.\*\*", text[start:end], re.MULTILINE)
            offer = text.index("AskUserQuestion", start + block.end())
            assert start + report.start() < at < offer, (
                f"{slug}: Hand over, or offer is not between the report and the offer"
            )
            paragraph = block.group(0)
            assert "`solo`" in paragraph and self.CYCLE_CALL in paragraph, (
                f"{slug}: a solo run does not print the cycle report"
            )
            assert "AskUserQuestion" not in paragraph, (
                f"{slug}: Hand over, or offer names AskUserQuestion, which moves the offer"
            )

    def test_every_handover_carries_from(self):
        for slug, target in self.CHAINING.items():
            text = skill_text(slug)
            start, end = self.final_step(text)
            step = text[start:end]
            handovers = re.findall(
                rf"invoke the `{target}` skill via the `Skill` tool with the "
                r"(?:single )?argument `([^`]*)`",
                step,
            )
            assert handovers, f"{slug}: no Skill-tool handover to {target}"
            assert set(handovers) == {f"v<version> from={slug}"}, (
                f"{slug}: a handover does not pass v<version> from={slug}: {handovers}"
            )
            assert "single argument `v<version>`" not in step, (
                f"{slug}: a handover still passes the bare version"
            )

    def test_design_picks_up_the_storm_without_requirements_text(self):
        # A clean handover arrives as `/feature-design v<N> from=feature-storm`
        # in a cleared conversation; reading that as "arguments present" would
        # fall through to asking what to design.
        text = skill_text("feature-design")
        start, end = step_span(text, 1)
        rule = re.search(r"^4\. Else, if .*$", text[start:end], re.MULTILINE)
        assert rule, "feature-design Step 1 has no rule 4"
        rule = rule.group(0)
        assert "no requirements text" in rule, "rule 4 is not conditioned on requirements text"
        for token in ("`solo`", "`from=`", "`version=<N>`"):
            assert token in rule, f"rule 4 never names {token}"
        start, end = step_span(text, 2)
        carve_out = next(
            line for line in text[start:end].splitlines() if "**One carve-out:**" in line
        )
        for stale in ("`$ARGUMENTS` was empty", "no arguments"):
            assert stale not in rule, f"rule 4 still says {stale!r}"
            assert stale not in carve_out, f"the Step 2 carve-out still says {stale!r}"

    def test_implement_commits_the_chains_own_artefacts_without_asking(self):
        # Characterization guard (R28): an unattended plan -> implement start
        # relies on this commit happening with no question.
        text = skill_text("feature-implement")
        bullet = next(
            line for line in text.splitlines()
            if line.lstrip().startswith("- **First, distinguish the chain's own churn")
        )
        assert "directly" in bullet and "`docs(...)` commit" in bullet
        assert "AskUserQuestion" not in bullet
        assert not re.search(r"\bask\b", bullet, re.IGNORECASE), (
            "feature-implement asks before committing the chain's own artefacts"
        )

    # --- The chain side: the session check and the handover --------------

    CHECK_RE = r"^\*\*Check the session\.\*\*.*$"
    LOAD_RE = r"^\*\*Load your customisations\.\*\*.*$"
    HOLD_RE = r"^\*\*The hold\.\*\*.*$"

    def test_step_1_order(self):
        # A relaunch ends the turn at the session check, so nothing that needs
        # closing may be opened before it; the customisations come first
        # because they may carry set-up the check should already see.
        for slug in FEATURE_SKILLS:
            text = skill_text(slug)
            start, end = step_span(text, 1)
            step = text[start:end]
            order = [
                re.search(self.LOAD_RE, step, re.MULTILINE),
                re.search(re.escape("**Resolving `${CLAUDE_PLUGIN_DATA}`.**"), step),
                re.search(self.CHECK_RE, step, re.MULTILINE),
                re.search(r"^\*\*Start the usage window\.\*\*", step, re.MULTILINE),
            ]
            assert all(order), f"{slug}: Step 1 lacks one of its four opening blocks"
            positions = [m.start() for m in order]
            assert positions == sorted(positions), (
                f"{slug}: Step 1 must run customisations -> session check -> usage window"
            )

    def test_check_the_session_is_guarded_and_mirrored(self):
        seen = set()
        for slug in FEATURE_SKILLS:
            block = re.search(self.CHECK_RE, skill_text(slug), re.MULTILINE)
            assert block, f"{slug}: no **Check the session.** paragraph"
            block = block.group(0)
            for phrase in ("session-control.extras", "does not exist", f"`ensure {slug}`",
                           "next: continue", "next: end-turn", "do not end your turn"):
                assert phrase in block, f"{slug}: Check the session never names {phrase!r}"
            seen.add(block.replace(slug, "<slug>"))
        assert len(seen) == 1, "the Check the session paragraph has drifted between skills"

    def test_customisation_and_start_blocks_are_reworded(self):
        loads = set()
        for slug in FEATURE_SKILLS:
            text = skill_text(slug)
            load = re.search(self.LOAD_RE, text, re.MULTILINE).group(0)
            assert load.startswith("**Load your customisations.** First in this step"), (
                f"{slug}: the customisation load does not open Step 1"
            )
            assert "**Start the usage window.** Immediately after the session check" in text, (
                f"{slug}: the usage window does not follow the session check"
            )
            loads.add(load.replace(slug, "<slug>"))
        assert len(loads) == 1, "the customisation-load line has drifted between skills"

    def test_hand_over_or_offer_wires_the_helper(self):
        seen = set()
        for slug, target in self.CHAINING.items():
            text = skill_text(slug)
            start, end = self.final_step(text)
            block = re.search(self.HANDOVER_RE, text[start:end], re.MULTILINE).group(0)
            for phrase in (
                "session-control.extras",
                f"handover from={slug}, to={target}, version=<version>, hold=<hold>",
                "next: end-turn", "next: inline", "next: stop", "next: offer",
            ):
                assert phrase in block, f"{slug}: Hand over, or offer never names {phrase!r}"
            seen.add(block.replace(slug, "<slug>").replace(target, "<next>"))
        assert len(seen) == 1, "the Hand over, or offer paragraph has drifted between skills"

    def test_each_chaining_skill_states_its_hold(self):
        holds = {
            "feature-storm": ("hold=none",),
            "feature-design": ("briefs-joint", "briefs", "none"),
            "feature-plan": ("deviations", "Deviations from design"),
        }
        for slug, phrases in holds.items():
            text = skill_text(slug)
            start, end = self.final_step(text)
            block = re.search(self.HOLD_RE, text[start:end], re.MULTILINE)
            assert block, f"{slug}: no **The hold.** paragraph in the final step"
            for phrase in phrases:
                assert phrase in block.group(0), f"{slug}: the hold never names {phrase!r}"

    def test_turn_end_constraint(self):
        for slug in FEATURE_SKILLS:
            text = skill_text(slug)
            constraints = text[text.index("## Constraints (non-negotiable)"):]
            bullet = re.search(
                r"^- \*\*A queued relaunch or handover is the one place this skill ends "
                r"its turn on a success path\*\*.*$",
                constraints, re.MULTILINE,
            )
            assert bullet, f"{slug}: no turn-end constraint for a queued relaunch or handover"
            assert "next: end-turn" in bullet.group(0)

    def test_catch_all_excepts_the_step_1_relaunch(self):
        # A relaunch ends the turn before the usage window opens, so a halted
        # report there would close a window that was never opened.
        for slug in FEATURE_SKILLS:
            bullet = re.search(
                r"^- \*\*Report the run usage before you stop\.\*\*.*$",
                skill_text(slug), re.MULTILINE,
            ).group(0)
            assert "Step 1 relaunch" in bullet and "no window to close" in bullet, (
                f"{slug}: the catch-all report does not except the Step 1 relaunch"
            )

    def test_claude_md_documents_session_control_and_the_cycle_report(self):
        # The wiki is outside the suite's reach; CLAUDE.md and the README are not.
        text = (REPO / "CLAUDE.md").read_text()
        for phrase in (
            "session-control", "{{CYCLE_USAGE}}", "twenty-one",
            "**Check the session**", "**Hand over, or offer**",
        ):
            assert phrase in text, f"CLAUDE.md never names {phrase!r}"
        assert "twenty feature-panel tokens" not in text, (
            "CLAUDE.md still counts twenty feature-panel tokens; the Usage tab made it twenty-one"
        )

    def test_readme_mentions_session_control(self):
        assert "/dev:skill-customize session-control" in (REPO / "README.md").read_text(), (
            "README.md never says how to opt in to session control"
        )


class TestUsageReportLifecycle:
    """The four chain skills report what a run cost, via the usage-report helper.

    Needed because the
    feature is spread across six files that nothing else forces to agree. The
    tracker template carries nine tokens, `scripts/usage_report.py` is the
    only thing that fills them, `skills/usage-report/SKILL.md` is the only
    skill that names them, and `bug-tracker-render` — the template's *second*
    consumer — has to blank them, or every regenerated bug tracker renders
    literal `{{DESIGN_USAGE}}` text.
    """

    def panel_span(self, text, panel):
        """(start, end) offsets of the tracker template's `panel-<panel>` section."""
        start = text.find(f'id="panel-{panel}"')
        assert start != -1, f"no `id=\"panel-{panel}\"` section in the template"
        return start, text.index("</section>", start)

    def test_eight_usage_tokens_exist_in_the_template(self):
        text = TRACKER_TEMPLATE.read_text()
        for panel, tokens in USAGE_TOKENS.items():
            start, end = self.panel_span(text, panel)
            for token in tokens:
                assert token in text, (
                    f"{token} not in templates/feature-tracker.html"
                )
                # Searched within the span, not by first index — the doc
                # comment at the top of the template legends all eight.
                assert token in text[start:end], (
                    f"{token} sits outside the {panel} panel"
                )

    def test_the_rendered_chip_and_table_are_styled_by_the_template(self):
        # The script owns the markup, the template owns its presentation, and
        # nothing makes the two agree: a renamed class renders an unstyled
        # table rather than failing anything.
        script, template = USAGE_SCRIPT.read_text(), TRACKER_TEMPLATE.read_text()
        for markup, selector in (
            ('<span class="chip usage">', ".chip.usage"),
            ('<table class="usage">', "table.usage"),
        ):
            assert markup in script, f"usage_report.py no longer renders {markup}"
            assert selector in template, (
                f"templates/feature-tracker.html has no `{selector}` rule, so "
                f"{markup} renders unstyled"
            )

    def test_script_token_map_matches_the_template(self):
        # Read as text, not imported: TRACKER_TOKENS is the script's half of
        # the contract and this asserts it names exactly the eight tokens the
        # template above was just shown to carry.
        block = re.search(
            r"^TRACKER_TOKENS[^=]*= \{(.*?)^\}", USAGE_SCRIPT.read_text(),
            re.DOTALL | re.MULTILINE,
        )
        assert block, "scripts/usage_report.py: no TRACKER_TOKENS mapping"
        named = set(re.findall(r"\{\{[A-Z0-9_]+\}\}", block.group(1)))
        expected = {token for pair in USAGE_TOKENS.values() for token in pair}
        assert named == expected, (
            "TRACKER_TOKENS disagrees with the template's usage tokens: "
            f"{named ^ expected}"
        )

    def test_the_cycle_token_sits_in_the_usage_panel(self):
        text = TRACKER_TEMPLATE.read_text()
        panel = re.search(r'<section\b[^>]*\bid="panel-usage"[^>]*>', text)
        assert panel, 'no id="panel-usage" section in the template'
        for attribute in ('role="tabpanel"', 'aria-labelledby="tab-usage"'):
            assert attribute in panel.group(0), f"the Usage panel lacks {attribute}"
        assert re.search(r"\shidden[\s>]", panel.group(0)), "the Usage panel is not hidden"
        start, end = self.panel_span(text, "usage")
        assert "{{CYCLE_USAGE}}" in text[start:end]
        assert start < text.index('id="panel-issues"'), "the Usage panel sits after Issues"

        tab = re.search(r'<button\b[^>]*\bid="tab-usage"[^>]*>(.*?)</button>', text, re.DOTALL)
        assert tab, 'no id="tab-usage" button in the template'
        opening = tab.group(0)[: tab.group(0).index(">") + 1]
        assert 'role="tab"' in opening and 'aria-controls="panel-usage"' in opening
        # data-kind="issues" is what hides a tab outside the bug tracker.
        assert "data-kind" not in opening, "the Usage tab must show in the feature view"
        assert "<span>Usage</span>" in tab.group(1)
        assert text.index('id="tab-implementation"') < tab.start() < \
            text.index('id="tab-issues"'), "the Usage tab sits outside Implementation…Issues"

    def test_the_cycle_fragment_is_styled_by_the_template(self):
        script, template = USAGE_SCRIPT.read_text(), TRACKER_TEMPLATE.read_text()
        for css_class in ("usage-scroll", "usage-note"):
            assert f'class="{css_class}"' in script, (
                f"usage_report.py no longer renders .{css_class}"
            )
            assert re.search(rf"^\s*\.{css_class}\s*\{{", template, re.MULTILINE), (
                f"templates/feature-tracker.html has no `.{css_class}` rule"
            )

    def test_script_cycle_token_matches_the_template(self):
        # Read as text, like TRACKER_TOKENS above.
        match = re.search(
            r'^CYCLE_TOKEN = "(\{\{[A-Z0-9_]+\}\})"', USAGE_SCRIPT.read_text(), re.MULTILINE
        )
        assert match, "scripts/usage_report.py: no CYCLE_TOKEN"
        text = TRACKER_TEMPLATE.read_text()
        start, end = self.panel_span(text, "usage")
        assert re.findall(r"\{\{[A-Z0-9_]+\}\}", text[start:end]) == [match.group(1)]
        legend = text[: text.index("-->", text.index("<!--"))]
        assert match.group(1) in legend, "the doc-comment legend does not name the token"

    def test_bug_tracker_render_blanks_twenty_one_tokens(self):
        # The bug tracker hides the feature panels but still renders their
        # text, so a token the renderer does not blank leaks as a literal
        # `{{...}}`. The blanking lives in scripts/render_bug_tracker.py; the
        # skill only runs it.
        from scripts import render_bug_tracker

        assert set(render_bug_tracker.FEATURE_PANEL_TOKENS) == set(FEATURE_PANEL_TOKENS), (
            "render_bug_tracker.py must blank exactly the twenty-one feature-panel tokens"
        )
        skill = BUG_TRACKER_SKILL.read_text()
        assert "scripts/render_bug_tracker.py" in skill, (
            "bug-tracker-render must delegate to scripts/render_bug_tracker.py"
        )
        assert "{{" not in skill, (
            "bug-tracker-render must not name tokens itself — the script owns the substitution"
        )

    # --- The helper skill itself --------------------------------------

    def test_usage_report_is_internal_only(self):
        frontmatter = re.match(r"---\n(.*?)\n---\n", USAGE_SKILL.read_text(), re.DOTALL)
        assert frontmatter, "usage-report: missing frontmatter"
        frontmatter = frontmatter.group(1)
        assert re.search(r"^user-invocable:\s*false\s*$", frontmatter, re.MULTILINE), (
            "usage-report must not be user-invocable — it is a call-site helper"
        )
        assert not re.search(
            r"^disable-model-invocation:\s*true", frontmatter, re.MULTILINE
        ), (
            "usage-report must stay model-invocable — the four chain skills "
            "invoke it through the Skill tool"
        )
        for pin in ("model", "effort"):
            assert not re.search(rf"^{pin}:", frontmatter, re.MULTILINE), (
                f"usage-report pins {pin} in frontmatter"
            )

    def test_usage_report_owns_the_usage_tokens(self):
        tokens = {token for pair in USAGE_TOKENS.values() for token in pair}
        tokens.add("{{CYCLE_USAGE}}")
        missing = sorted(t for t in tokens if t not in USAGE_SKILL.read_text())
        assert not missing, f"usage-report does not name its own tokens: {missing}"
        # Sole *filling* owner. bug-tracker-render is the one other skill
        # allowed to name them, and it blanks rather than fills (design §5
        # C6); anyone else naming them would be a second writer.
        for skill_file in all_skill_files():
            if skill_file.parent.name in ("usage-report", "bug-tracker-render"):
                continue
            also = sorted(t for t in tokens if t in skill_file.read_text())
            assert not also, f"{skill_file.parent.name} also names {also}"

    def test_usage_report_documents_the_cycle_forms(self):
        text = USAGE_SKILL.read_text()
        inputs = next(
            (b for b in fenced_blocks(text) if b.startswith("start <slug>\n")), None
        )
        assert inputs, "usage-report: no fenced input block"
        for form in ("cycle feature_version=<N>[, tracker_file=<path>]", "cycle=<true|false>"):
            assert form in inputs, f"usage-report's input block never names {form!r}"
        start, end = step_span(text, 2)
        for flag in ("--cycle", "cycle --feature-version"):
            assert flag in text[start:end], f"usage-report Step 2 never runs {flag!r}"
        skips = [line for line in text.splitlines() if line.startswith("| `")]
        for skip in ("no feature version to report a cycle for",
                     "no logged runs for v<N> in this repo"):
            assert any(skip in line for line in skips), (
                f"usage-report's skip table never names {skip!r}"
            )

    def test_usage_chip_is_never_a_timestamp_chip(self):
        # feature-list derives a feature's last-activity date by matching
        # `Updated <date>` in the tracker's chips. A usage chip in that shape
        # makes every feature report the wrong date, and nothing else catches
        # it — feature-list would simply read a plausible wrong number.
        text = USAGE_SKILL.read_text()
        assert "feature-list" in text, (
            "usage-report must name feature-list as the reason for the chip shape"
        )
        constraint = next(
            (line for line in text.splitlines() if "`Updated`" in line), None
        )
        assert constraint, "usage-report never states the feature-list chip constraint"
        assert "never" in constraint.lower(), (
            f"the chip constraint is not stated as a prohibition: {constraint!r}"
        )

    def test_usage_report_never_calls_feature_resolve(self):
        text = USAGE_SKILL.read_text()
        assert "feature-resolve" in text, (
            "usage-report should record that it never calls feature-resolve — it "
            "takes its pathing as input (the feature-mockup precedent)"
        )
        for line in text.splitlines():
            if "feature-resolve" in line:
                assert "never" in line.lower(), (
                    "usage-report mentions feature-resolve outside a "
                    f"'never calls' sentence: {line!r}"
                )

    def test_the_skill_holds_no_transcript_schema_knowledge(self):
        # All schema knowledge stays in scripts/usage_report.py, so a
        # transcript-format change is a one-file fix (design §5, C2).
        text = USAGE_SKILL.read_text()
        leaked = [
            field
            for field in (
                "requestId",
                "output_tokens_details",
                "cache_creation_input_tokens",
                "cache_read_input_tokens",
                "ephemeral_1h_input_tokens",
                "ephemeral_5m_input_tokens",
                "server_tool_use",
                "service_tier",
            )
            if field in text
        ]
        assert not leaked, f"usage-report names transcript schema fields: {leaked}"

    # --- The start call sites in the four chain skills -----------------

    START_RE = r"^\*\*Start the usage window\.\*\*.*$"

    def test_each_skill_starts_usage_with_its_own_slug(self):
        for slug in FEATURE_SKILLS:
            line = re.search(self.START_RE, skill_text(slug), re.MULTILINE)
            assert line, f"{slug}: no usage-start block"
            assert f"`start {slug}`" in line.group(0), (
                f"{slug}: opens the usage window with something other than its "
                f"own slug — the marker is keyed on session and slug, so a "
                f"wrong one is reported by whichever skill owns it"
            )

    def test_start_lives_in_step_1_not_step_0(self):
        # Step 0 is the
        # confirmation gate, and a marker written before it outlives a
        # declined run with no report to clear it.
        for slug in FEATURE_SKILLS:
            text = skill_text(slug)
            at = re.search(self.START_RE, text, re.MULTILINE).start()
            start, end = step_span(text, 1)
            assert start < at < end, (
                f"{slug}: the usage window is opened outside Step 1 — a "
                f"declined Step 0 confirmation would strand the marker"
            )

    def test_start_blocks_are_mirrored(self):
        seen = {
            re.search(self.START_RE, skill_text(slug), re.MULTILINE)
            .group(0)
            .replace(slug, "<slug>")
            for slug in FEATURE_SKILLS
        }
        assert len(seen) == 1, (
            "the usage-start block has drifted between feature-* skills"
        )

    # --- The report call sites and their deliberate asymmetry ---------

    REPORT_RE = r"^\*\*Report the run usage\.\*\*.*$"

    def final_step_span(self, text):
        """(start, end) offsets of the skill's highest-numbered Step section."""
        last = max(int(n) for n in re.findall(r"^## Step (\d+) —", text, re.MULTILINE))
        return step_span(text, last)

    def test_each_skill_reports_with_its_own_slug(self):
        for slug in FEATURE_SKILLS:
            text = skill_text(slug)
            line = re.search(self.REPORT_RE, text, re.MULTILINE)
            assert line, f"{slug}: no usage-report block"
            assert f"report {slug}" in line.group(0), (
                f"{slug}: closes a usage window that is not its own — the "
                f"marker is keyed on session and slug"
            )
            start, end = self.final_step_span(text)
            assert start < line.start() < end, (
                f"{slug}: the usage report is not in its final step, so an "
                f"earlier return would leave the window open"
            )

    def test_report_precedes_the_offer_for_the_three_chaining_skills(self):
        # These three hand over through the Skill tool on acceptance and never
        # return to the step, so a report placed after the offer would
        # silently never run.
        for slug in ("feature-storm", "feature-design", "feature-plan"):
            text = skill_text(slug)
            at = re.search(self.REPORT_RE, text, re.MULTILINE).start()
            start, end = self.final_step_span(text)
            offer = text.index("AskUserQuestion", start)
            assert at < offer, (
                f"{slug}: the usage report follows the chain offer — on the "
                f"hand-over branch it would never run"
            )

    def test_implement_reports_after_the_eval_relay(self):
        # The one deliberate asymmetry, and the one most likely to be tidied
        # into line with the three above. feature-implement's final question
        # hands over to nothing and control returns on every branch, so the
        # report sits last — which is the only position that can include the
        # eval subagents the user chose to run inside the measured window.
        text = skill_text("feature-implement")
        at = re.search(self.REPORT_RE, text, re.MULTILINE).start()
        start, _ = self.final_step_span(text)
        offer = text.index("AskUserQuestion", start)
        relay = text.index("When both return", start)
        assert at > offer, (
            "feature-implement: the usage report precedes its eval offer, so "
            "an accepted eval run falls outside the window it reports"
        )
        assert at > relay, (
            "feature-implement: the usage report precedes the eval relay"
        )

    # --- Where the cycle report prints: wherever the chain stops ---------

    CYCLE_CALL = "cycle feature_version=<version>, tracker_file=<tracker_file>"

    def test_report_blocks_are_quiet(self):
        # A stage that hands over prints nothing; the cycle prints once,
        # where the chain stops.
        for slug in FEATURE_SKILLS:
            line = re.search(self.REPORT_RE, skill_text(slug), re.MULTILINE).group(0)
            assert "prints the run's usage table" not in line, (
                f"{slug}: the report block still promises a per-stage table"
            )
            if slug != "feature-implement":
                assert "prints nothing" in line, f"{slug}: the report block is not quiet"

    def test_implement_report_prints_the_cycle(self):
        # Implement hands over to nothing, so its end is always a chain stop.
        line = re.search(self.REPORT_RE, skill_text("feature-implement"), re.MULTILINE)
        assert "cycle=true" in line.group(0), (
            "feature-implement: the final report does not print the cycle"
        )

    def test_the_chaining_skills_print_the_cycle_when_declined(self):
        for slug in ("feature-storm", "feature-design", "feature-plan"):
            text = skill_text(slug)
            start, end = self.final_step_span(text)
            offer = text.index("AskUserQuestion", start)
            call = text.find(self.CYCLE_CALL, offer, end)
            assert call != -1, f"{slug}: the declined offer prints no cycle report"
            assert call < text.index("**Next step:**", offer), (
                f"{slug}: the cycle report follows the next-step line"
            )

    def test_reporting_before_any_stop_is_a_constraint(self):
        # The enumerated early exits cannot cover every halt; without the
        # catch-all an unanticipated stop leaves a marker and no log entry.
        for slug in FEATURE_SKILLS:
            bullet = re.search(
                r"^- \*\*Report the run usage before you stop\.\*\*.*$",
                skill_text(slug), re.MULTILINE,
            )
            assert bullet, f"{slug}: no catch-all constraint reporting usage on early exits"
            assert "outcome=halted, cycle=true" in bullet.group(0), (
                f"{slug}: the catch-all report does not print the cycle"
            )

    def test_early_exits_report_halted(self):
        # A halted run still cost tokens. Each enumerated early exit has to
        # say so, or those runs vanish from the log and skew every average —
        # and the chain stops there, so it prints the cycle.
        exits = {
            # Step 2's relay, not the Execution-model paragraph that also
            # names the protocol — the relay is the code path that stops.
            "feature-plan": ("If the message starts with `BLOCKED:`",),
            "feature-implement": ("Tests already failing", "## Step 6 —"),
        }
        for slug, anchors in exits.items():
            text = skill_text(slug)
            for anchor in anchors:
                where = text.index(anchor)
                window = text[where : where + 4000]
                for part in ("outcome=halted", "cycle=true", "tracker_file=<tracker_file>"):
                    assert part in window, (
                        f"{slug}: the early exit at {anchor!r} does not report {part}"
                    )



def test_no_stale_storm_section_references():
    files = all_skill_files() + [REPO / "CLAUDE.md"]
    offenders = [
        f"{path.relative_to(REPO)}: {pattern!r}"
        for path in files
        for pattern in STALE_STORM_REFERENCES
        if pattern in path.read_text()
    ]
    assert not offenders, "stale pre-renumbering storm references:\n" + "\n".join(offenders)


def test_no_stale_serial_loop_references():
    files = all_skill_files() + [REPO / "CLAUDE.md"]
    offenders = [
        f"{path.relative_to(REPO)}: {pattern!r}"
        for path in files
        for pattern in STALE_SERIAL_REFERENCES
        if pattern in path.read_text()
    ]
    assert not offenders, "stale pre-parallel stage-loop references:\n" + "\n".join(offenders)


def test_frontmatter_contract():
    # Lenient line-based parsing rather than strict YAML: some description
    # fields legitimately contain ": " mid-line, which the plugin loader
    # accepts but a strict YAML parser would reject.
    for skill_file in all_skill_files():
        text = skill_file.read_text()
        m = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
        assert m, f"{skill_file}: missing frontmatter"
        frontmatter = m.group(1)
        # name is optional (the loader derives it from the directory), but
        # when present it must match the directory name.
        name = re.search(r"^name:\s*(\S+)\s*$", frontmatter, re.MULTILINE)
        if name:
            assert name.group(1) == skill_file.parent.name, (
                f"{skill_file}: frontmatter name {name.group(1)!r} != directory name"
            )
        assert re.search(r"^description:\s*\S", frontmatter, re.MULTILINE), (
            f"{skill_file}: frontmatter has no description"
        )


def test_terminology_block_mirrored():
    blocks = {}
    for slug in FEATURE_SKILLS:
        text = (SKILLS / slug / "SKILL.md").read_text()
        m = re.search(r"^\*\*Terminology \(plugin-wide\)\.\*\*.*$", text, re.MULTILINE)
        assert m, f"{slug}: terminology block missing"
        blocks[slug] = m.group(0)
    assert len(set(blocks.values())) == 1, (
        "the plugin-wide terminology block has drifted between feature-* skills"
    )


def test_skill_tokens_exist_in_templates():
    template_text = "".join(p.read_text() for p in sorted(TEMPLATES.glob("*.html")))
    for skill_file in all_skill_files():
        tokens = set(TEMPLATE_TOKEN_RE.findall(skill_file.read_text()))
        for token in sorted(tokens - GENERIC_TOKEN_NAMES):
            assert f"{{{{{token}}}}}" in template_text, (
                f"{skill_file.parent.name}: {{{{{token}}}}} not found in any template"
            )


def test_eval_type_literals_consistent():
    text = E2E_SKILL.read_text()

    table = set(re.findall(r"^\s*\| `(\w+)` \|", text, re.MULTILINE))
    assert table == EVAL_TYPES, "Step 1 selection table disagrees with the canonical set"

    contract = re.search(r"eval_type: <([a-z_|]+)>", text)
    assert contract, "output contract eval_type line not found"
    assert set(contract.group(1).split("|")) == EVAL_TYPES, (
        "output contract disagrees with the canonical set"
    )

    step4_line = next(
        (line for line in text.splitlines() if "literal strings" in line), None
    )
    assert step4_line, "Step 4 literal-strings sentence not found"
    assert set(re.findall(r"`(\w+)`", step4_line)) >= EVAL_TYPES, (
        "Step 4 literal-strings list disagrees with the canonical set"
    )


class TestSkillCustomizeContract:
    """skill-customize stores per-skill behaviour overrides in the plugin's data dir.

    Two halves of its contract break silently under a well-meaning edit.

    The *resolution* half: ``${CLAUDE_PLUGIN_DATA}`` is a plugin-config
    substitution token, not an exported environment variable — Claude Code
    expands it in hook / MCP / LSP command strings and nowhere else, so a skill
    that simply reads ``$CLAUDE_PLUGIN_DATA`` from its shell gets an empty
    string and silently writes to ``/<slug>.extras``. Every consumer therefore
    resolves the directory the same documented way, and because the writer and
    each reader must agree on the answer, that ladder is a mirrored block
    guarded verbatim across every consumer.

    The *authority* half: a customisation refines a skill, it never overrides a
    rule the skill marks non-negotiable. Drop that sentence and the extras file
    becomes a way to talk any skill out of its own safety constraints.
    """

    CUSTOMIZE_SKILL = SKILLS / "skill-customize" / "SKILL.md"
    # Skills wired to load their own .extras. Every test below runs against
    # all of them; add a slug here when you wire a new reader.
    READERS = (
        "feature-mockup",
        "feature-storm",
        "feature-design",
        "feature-plan",
        "feature-implement",
        "design-language-update",
        "session-control",
    )
    # Readers whose Step 0 is the proactive-invocation confirmation gate. The
    # load must sit *after* it: a run the
    # user declined must not have done work first. feature-mockup and
    # session-control are excluded because they have no gate (their callers
    # already gated) and their load IS Step 0.
    GATED_READERS = (
        "feature-storm",
        "feature-design",
        "feature-plan",
        "feature-implement",
        "design-language-update",
    )
    # Readers that hand their real work to subagents. A subagent starts with a
    # fresh context and cannot resolve the data directory reliably, so the main
    # agent loads once and passes the text down in the brief — exactly as it
    # keeps the usage window to itself. Miss this and
    # customising feature-implement changes nothing, because Step 5 is
    # delegated and the customisations never reach the agent doing the work.
    DELEGATING_READERS = ("feature-plan", "feature-implement")
    # The marker introducing the mirrored resolution ladder in every consumer.
    LADDER_MARKER = "**Resolving `${CLAUDE_PLUGIN_DATA}`.**"

    def customize_text(self):
        return self.CUSTOMIZE_SKILL.read_text()

    def frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.customize_text(), re.DOTALL)
        assert m, "skill-customize: missing frontmatter"
        return m.group(1)

    def load_section(self, text, where):
        """The load block: from the resolution marker to the next `## ` heading.

        For feature-mockup that is its Step 0 body; for a chain skill it is the
        remainder of Step 1. Rules that must live *with* the load are asserted
        against this window rather than the whole file, or a chain skill would
        pass on the strength of prose that has nothing to do with customisation.
        """
        i = text.find(self.LADDER_MARKER)
        assert i != -1, f"{where}: missing the {self.LADDER_MARKER} block"
        nxt = re.search(r"^## ", text[i:], re.MULTILINE)
        return text[i:i + nxt.start()] if nxt else text[i:]

    def ladder(self, text, where):
        """The fenced block following the resolution marker in one consumer."""
        i = text.find(self.LADDER_MARKER)
        assert i != -1, f"{where}: missing the {self.LADDER_MARKER} block"
        m = re.search(r"^```[a-z]*\n(.*?)^```", text[i:], re.DOTALL | re.MULTILINE)
        assert m, f"{where}: the resolution marker is not followed by a fenced ladder"
        return m.group(1)

    def test_skill_exists(self):
        assert self.CUSTOMIZE_SKILL.exists(), "skills/skill-customize/SKILL.md is missing"

    def test_is_user_facing_and_model_invocable(self):
        # Typed by the user as /skill-customize, and reachable by the model when
        # the user says "make /feature-mockup always do X" in plain words.
        frontmatter = self.frontmatter()
        assert re.search(r"^user-invocable:\s*true\s*$", frontmatter, re.MULTILINE), (
            "skill-customize must be user-invocable"
        )
        assert not re.search(
            r"^disable-model-invocation:\s*true\s*$", frontmatter, re.MULTILINE
        ), "skill-customize must stay model-invocable"
        for pin in ("model", "effort"):
            assert not re.search(rf"^{pin}:", frontmatter, re.MULTILINE), (
                f"skill-customize pins {pin} in frontmatter"
            )

    def test_declares_an_argument_hint(self):
        assert re.search(r"^argument-hint:\s*\S", self.frontmatter(), re.MULTILINE), (
            "skill-customize takes a skill name — it must declare an argument-hint"
        )

    def test_validates_the_slug_against_the_skills_directory(self):
        # The legal set is whatever is on disk. A hardcoded roster goes stale
        # the moment a skill is added, and the failure is a false "unknown
        # skill" rejection the user cannot work around.
        text = self.customize_text()
        assert re.search(r"skills/\s*`?\s*director|`skills/`", text) or "skills/" in text, (
            "skill-customize must derive the legal slugs from the skills/ directory"
        )
        assert "never" in text.lower() and "hardcod" in text.lower(), (
            "skill-customize must forbid hardcoding the list of skills"
        )

    def test_extras_filename_shape_is_shared(self):
        assert "<skill_name>.extras" in self.customize_text(), (
            "skill-customize must document the <skill_name>.extras filename"
        )
        for slug in self.READERS:
            section = self.load_section(skill_text(slug), slug)
            assert f"{slug}.extras" in section, (
                f"{slug}: the load block must name its own {slug}.extras file"
            )

    def test_documents_that_the_variable_is_not_an_env_var(self):
        # The whole reason the ladder exists. Without this sentence the next
        # editor "simplifies" it back to $CLAUDE_PLUGIN_DATA and every write
        # lands outside the data directory.
        for where, text in [("skill-customize", self.customize_text())] + [
            (slug, skill_text(slug)) for slug in self.READERS
        ]:
            # Whitespace-normalised: the fact must be stated, but the prose is
            # free to wrap wherever it reads best.
            flat = " ".join(text.split())
            assert "not an exported environment variable" in flat, (
                f"{where}: must state that ${{CLAUDE_PLUGIN_DATA}} is not an env var"
            )

    def test_resolution_ladder_is_mirrored(self):
        canonical = self.ladder(self.customize_text(), "skill-customize")
        assert "CLAUDE_CONFIG_DIR" in canonical, (
            "the resolution ladder must fall back through $CLAUDE_CONFIG_DIR"
        )
        assert "plugins/data/" in canonical, (
            "the resolution ladder must name <config-dir>/plugins/data/"
        )
        for slug in self.READERS:
            assert self.ladder(skill_text(slug), slug) == canonical, (
                f"the ${{CLAUDE_PLUGIN_DATA}} resolution ladder has drifted between "
                f"skill-customize and {slug} — writer and reader would disagree on "
                f"which file is the customisation"
            )

    def test_customisations_never_override_non_negotiable_constraints(self):
        assert re.search(r"non-negotiable", self.customize_text(), re.IGNORECASE), (
            "skill-customize: must state that a customisation cannot override a "
            "non-negotiable constraint"
        )
        for slug in self.READERS:
            # Asserted inside the load block: every skill in this plugin has a
            # `Constraints (non-negotiable)` heading, so a whole-file search
            # would pass on that alone and guard nothing.
            section = self.load_section(skill_text(slug), slug)
            assert re.search(r"non-negotiable", section, re.IGNORECASE), (
                f"{slug}: the load block must state that a customisation cannot "
                f"override a non-negotiable constraint"
            )

    def test_shows_the_file_verbatim(self):
        text = self.customize_text()
        assert re.search(r"verbatim", text, re.IGNORECASE), (
            "skill-customize must share the extras file verbatim when asked"
        )
        assert re.search(r"never summaris|never summariz|do not summaris|do not summariz",
                         text, re.IGNORECASE), (
            "skill-customize must forbid summarising the file instead of showing it"
        )

    def test_is_not_part_of_the_feature_chain(self):
        # Same posture as bug-submit and feature-list: no resolver (it would
        # allocate feature folders), no lessons log, no usage window.
        text = self.customize_text()
        for helper in ("feature-resolve", "lessons-capture", "usage-report"):
            assert helper in text, (
                f"skill-customize must state that it never calls {helper}"
            )
        tools = re.search(r"^allowed-tools:\s*(.+)$", self.frontmatter(), re.MULTILINE)
        assert tools, "skill-customize: no allowed-tools line"
        assert not re.search(r"\bSkill\b", tools.group(1)), (
            "skill-customize must not hold the Skill tool — it calls nothing"
        )

    def test_readers_load_extras_before_doing_any_work(self):
        # The load has to happen before the work it can change. feature-mockup
        # puts it in Step 0, ahead of Step 1's is-there-a-surface decision; the
        # chain skills put it in Step 1 beside the usage
        # window. Either way it must be settled before Step 2.
        for slug in self.READERS:
            text = skill_text(slug)
            load = text.find(self.LADDER_MARKER)
            step2 = re.search(r"^## Step 2 —", text, re.MULTILINE)
            assert step2, f"{slug}: no `## Step 2` heading"
            assert 0 < load < step2.start(), (
                f"{slug}: the customisation load must be settled before Step 2"
            )

    def test_gated_readers_load_after_their_confirmation_gate(self):
        # Step 0 is the
        # proactive-invocation gate, and a run the user declined must not have
        # read, announced or applied anything first.
        for slug in self.GATED_READERS:
            text = skill_text(slug)
            gate = re.search(r"^## Step 0 —", text, re.MULTILINE)
            assert gate, f"{slug}: no `## Step 0` gate heading"
            step1 = re.search(r"^## Step 1 —", text, re.MULTILINE)
            assert step1, f"{slug}: no `## Step 1` heading"
            load = text.find(self.LADDER_MARKER)
            assert load > step1.start(), (
                f"{slug}: the customisation load must sit in Step 1, after the "
                f"Step 0 confirmation gate — not before it"
            )

    def test_delegating_readers_pass_customisations_into_the_subagent_brief(self):
        # feature-plan delegates Steps 3-10 and feature-implement delegates its
        # stage loop. If the brief omits the customisations, the agent doing the
        # work never sees them and the whole feature is inert for those skills.
        for slug in self.DELEGATING_READERS:
            text = skill_text(slug)
            brief = re.search(
                r"^(?:A|The) subagent starts with a fresh context.*?(?=^#{2,4} )",
                text,
                re.DOTALL | re.MULTILINE,
            )
            assert brief, f"{slug}: could not locate the subagent briefing list"
            assert re.search(r"customisation", brief.group(0), re.IGNORECASE), (
                f"{slug}: the subagent brief must pass the loaded customisations "
                f"down — otherwise customising this skill changes nothing"
            )

    def test_readers_treat_a_missing_extras_file_as_a_silent_no_op(self):
        # The common path by far. A reader that announces "no customisations"
        # every run adds a line of noise to every mockup ever drawn.
        for slug in self.READERS:
            section = self.load_section(skill_text(slug), slug)
            assert re.search(r"silent|say nothing|no output", section, re.IGNORECASE), (
                f"{slug}: a missing .extras file must be a silent no-op"
            )


class TestDesignLanguageContract:
    """design-language-update is the single writer of DESIGN.md and its specimen.

    The skill decides the managed region's content; scripts/design_language.py
    does every deterministic file operation, and templates/design-specimen.html
    owns the specimen's presentation. These tests pin the strings the three
    share, and the posture that keeps the skill safe to run from feature-design
    in any repo: no repo gate, no git, no Edit tool, no chain helpers.
    """

    SKILL = SKILLS / "design-language-update" / "SKILL.md"
    TEMPLATE = TEMPLATES / "design-specimen.html"
    RESULT_KEYS = (
        "status", "mode", "design_md", "classification", "specimen",
        "specimen_url", "decisions", "drift", "pending", "notes",
    )

    def skill_text(self):
        assert self.SKILL.exists(), "skills/design-language-update/SKILL.md is missing"
        return self.SKILL.read_text()

    def frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.skill_text(), re.DOTALL)
        assert m, "design-language-update: missing frontmatter"
        return m.group(1)

    def test_frontmatter(self):
        frontmatter = self.frontmatter()
        assert re.search(r"^user-invocable:\s*true\s*$", frontmatter, re.MULTILINE)
        assert not re.search(r"^disable-model-invocation:\s*true\s*$", frontmatter, re.MULTILINE), (
            "design-language-update must stay model-invocable"
        )
        assert re.search(r'^argument-hint:\s*"\[fresh\|render\]"\s*$', frontmatter, re.MULTILINE)
        for pin in ("model", "effort"):
            assert not re.search(rf"^{pin}:", frontmatter, re.MULTILINE), (
                f"design-language-update pins {pin} in frontmatter"
            )

    def test_runs_in_any_repo(self):
        text = self.skill_text()
        assert "only runs inside the dev-skills" not in text
        assert "jq -r .name" not in text, "no plugin-identity gate"
        assert re.search(r"runs in any repo", text, re.IGNORECASE)

    def test_view_harvest_is_capped(self):
        # A brownfield repo with inline styles and no token layer would
        # otherwise read views without limit inside /feature-design.
        text = self.skill_text()
        start, end = step_span(text, 3)
        step3 = text[start:end]
        cap = re.search(r"at most \*\*(\d+)\*\* view files", step3)
        assert cap, "Step 3 must cap the views tier at a fixed number of files"
        assert int(cap.group(1)) <= 10
        assert "fan-in" in step3, "the cap must say which views to read first"
        assert "Step 6" in step3, "sections the cap leaves unevidenced go to the catalogue"
        assert re.search(r"`notes`", step3), "a capped harvest is reported in notes"

    def test_documents_its_two_outputs_and_never_commits(self):
        text = self.skill_text()
        for output in ("DESIGN.md", "design/specimen.html"):
            assert output in text
        assert re.search(r"never commits? or push", text, re.IGNORECASE)
        tools = re.search(r"^allowed-tools:\s*(.+)$", self.frontmatter(), re.MULTILINE)
        assert tools, "design-language-update: no allowed-tools line"
        listed = [tool.strip() for tool in tools.group(1).split(",")]
        assert "Edit" not in listed, "the skill never edits DESIGN.md — the script splices it"
        assert "Bash" not in listed, "a bare Bash grant would make never-commit a promise, not a fact"
        assert not any(tool.startswith("Bash(git") for tool in listed)

    def test_marker_strings_match_the_script(self):
        from scripts import design_language as dl

        text = self.skill_text()
        assert dl.START in text and dl.END in text, "the skill and the script spell the markers differently"
        assert dl.HASH_MARKER in self.TEMPLATE.read_text()

    def test_template_tokens_agree_both_ways(self):
        skill_tokens = set(TEMPLATE_TOKEN_RE.findall(self.skill_text()))
        template_tokens = set(TEMPLATE_TOKEN_RE.findall(self.TEMPLATE.read_text()))
        assert template_tokens, "design-specimen.html defines no tokens"
        assert skill_tokens == template_tokens, (
            f"skill-only: {sorted(skill_tokens - template_tokens)}; "
            f"template-only: {sorted(template_tokens - skill_tokens)}"
        )

    def test_result_block_declares_every_key(self):
        text = self.skill_text()
        block = re.search(r"^design-language-update result\n---\n(.*?)^```", text, re.DOTALL | re.MULTILINE)
        assert block, "design-language-update: result block not found"
        keys = tuple(re.findall(r"^([a-z_]+):", block.group(1), re.MULTILINE))
        assert keys == self.RESULT_KEYS

    def test_never_calls_chain_helpers(self):
        for line in self.skill_text().splitlines():
            for helper in ("feature-resolve", "lessons-capture", "usage-report"):
                if helper in line:
                    assert "never" in line.lower(), f"names {helper} without 'never': {line[:120]}"

    def test_arguments_are_closed(self):
        text = self.skill_text()
        for form in ("`fresh`", "`render`", "caller=feature-design", "mode=record", "caller=feature-implement", "mode=settle"):
            assert form in text, f"design-language-update never documents {form}"
        assert "design-language-update: refused — unknown argument" in text

    def test_settle_runs_through_the_script_and_never_asks(self):
        # feature-implement settles its own version's pending decisions at the
        # end of a complete run. It must not prompt: the user already decided
        # them in feature-design, and the next reconcile reports any drift.
        from scripts import design_language as dl

        text = self.skill_text()
        assert "settle" in dl.COMMANDS, "the script has no settle subcommand"
        assert "python3 <script> settle --file" in text
        start, end = step_span(text, 0)
        assert "caller=feature-implement" in text[start:end], "Step 0 must not gate feature-implement's settle"
        constraints = text.split("## Constraints (non-negotiable)")[1]
        closed = next(line for line in constraints.splitlines() if "Clarification is closed" in line)
        assert "settle" in closed, "settle mode must be listed among the modes that never ask"

    def test_caller_runs_continue_the_turn(self):
        assert "do not end your turn" in self.skill_text().lower()

    # --- feature-design: the caller (R9) ---

    @staticmethod
    def span(text, start, end):
        """The text between two headings; asserts both exist, in order."""
        assert start in text, f"heading {start!r} not found"
        rest = text.split(start, 1)[1]
        assert end in rest, f"heading {end!r} not found after {start!r}"
        return rest.split(end, 1)[0]

    def test_feature_design_reconciles_before_5a(self):
        before_5a = self.span(DESIGN_SKILL.read_text(), "## Step 5 —", "### 5a.")
        assert "design-language-update" in before_5a, (
            "feature-design must reconcile DESIGN.md before 5a decides on a mockup"
        )
        assert "caller=feature-design" in before_5a
        assert "do not end your turn" in before_5a.lower(), (
            "the reconcile runs inline: feature-design must carry on into 5a"
        )

    def test_feature_design_records_deltas_in_5c(self):
        step_5c = self.span(DESIGN_SKILL.read_text(), "### 5c.", "## Step 6 —")
        assert "mode=record" in step_5c, "5c never writes accepted deltas back"
        assert "`language_deltas`" in step_5c

    def test_design_template_has_design_language_subsection(self):
        step_6a = self.span(DESIGN_SKILL.read_text(), "### 6a.", "### 6b.")
        template = next(
            (block for block in fenced_blocks(step_6a) if "## 5. Design" in block), None
        )
        assert template, "feature-design 6a: design template not found"
        assert "**Design language**" in template

    def test_step_7_has_the_conformance_lens(self):
        step_7 = self.span(DESIGN_SKILL.read_text(), "## Step 7 —", "## Step 8 —")
        assert "**Design-language conformance**" in step_7

    def test_step_8_links_design_md_and_specimen(self):
        step_8 = self.span(DESIGN_SKILL.read_text(), "## Step 8 —", "## Step 9 —")
        for link in ("../../DESIGN.md", "../../design/specimen.html"):
            assert link in step_8, f"the tracker's Design panel never links {link}"

    def test_feature_design_never_writes_design_md(self):
        constraints = DESIGN_SKILL.read_text().split("## Constraints (non-negotiable)")[1]
        assert any(
            "DESIGN.md" in line and "design-language-update" in line
            for line in constraints.splitlines()
        ), "feature-design's constraints must leave DESIGN.md to design-language-update"

    # --- feature-mockup: reads DESIGN.md, never writes it (R10) ---

    def test_feature_mockup_reads_design_md(self):
        text = skill_text("feature-mockup")
        start, end = step_span(text, 2)
        step_2 = text[start:end]
        assert "DESIGN.md" in step_2, "feature-mockup Step 2 never grounds in DESIGN.md"
        assert "AskUserQuestion" not in step_2, (
            "the greenfield interview belongs to design-language-update now"
        )

    def test_feature_mockup_never_writes_design_md(self):
        constraints = skill_text("feature-mockup").split("## Constraints (non-negotiable)")[1]
        assert any(
            "DESIGN.md" in line and "never" in line.lower()
            for line in constraints.splitlines()
        ), "feature-mockup's constraints must state it never writes DESIGN.md"

    def test_feature_mockup_drops_the_stale_claims(self):
        text = skill_text("feature-mockup")
        assert "read again by `/feature-plan` and `/feature-implement`" not in text, (
            "plan and implement read the design, which cites the mockup — not the mockup"
        )
        assert "which design language wins on a greenfield project" not in text

    # --- feature-plan and feature-implement: consume DESIGN.md (R11, R12) ---

    def test_feature_plan_step_3_reads_design_md(self):
        text = skill_text("feature-plan")
        start, end = step_span(text, 3)
        assert "DESIGN.md" in text[start:end], "feature-plan Step 3 never reads DESIGN.md"

    def test_plan_stage_template_lists_design_md(self):
        template = next(
            (b for b in fenced_blocks(skill_text("feature-plan")) if "### Stage 1 —" in b), None
        )
        assert template, "feature-plan: stage template not found"
        refs = next(
            (l for l in template.splitlines() if l.startswith("**Design references:**")), None
        )
        assert refs, "feature-plan: stage template has no **Design references:** line"
        assert "DESIGN.md" in refs, "UI stages must list DESIGN.md among their design references"

    def test_feature_implement_consumes_design_md(self):
        text = skill_text("feature-implement")
        for n in (2, 3):
            start, end = step_span(text, n)
            assert "DESIGN.md" in text[start:end], f"feature-implement Step {n} never names DESIGN.md"
        start, end = step_span(text, 3)
        assert "design/specimen.html" in text[start:end], (
            "Step 3's churn rule must commit the specimen with DESIGN.md"
        )
        contract = self.span(text, "#### Subagent contract", "#### Parallel addendum")
        assert "- **Design language**" in contract, (
            "stage subagents must be briefed with the DESIGN.md path"
        )
        assert "Design-language conformance" in self.span(text, "### 5g.", "### 5h.")

    def test_feature_implement_settles_its_pending_decisions(self):
        # Nothing else moves `pending v<N>` to `active`. Without this call the
        # run ends by telling the user to run /design-language-update.
        text = skill_text("feature-implement")
        start, end = step_span(text, 8)
        paragraphs = text[start:end].split("\n\n")
        settle = next((p for p in paragraphs if "mode=settle" in p), None)
        assert settle, "feature-implement Step 8 never settles the version's pending decisions"
        assert "caller=feature-implement, mode=settle, version=<version>" in settle
        assert "partial" in settle.lower(), "a partial run must leave the decisions pending"
        assert "do not end your turn" in settle.lower(), "the settle runs inline: Step 8 must carry on"
        commit = next((p for p in paragraphs if p.startswith("Finish by committing")), None)
        assert commit, "feature-implement Step 8: commit paragraph not found"
        for output in ("DESIGN.md", "design/specimen.html"):
            assert output in commit, f"Step 8's commit must include {output} after a settle"
        constraints = text.split("## Constraints (non-negotiable)")[1]
        assert any(
            "mode=settle" in line and "never" in line.lower() for line in constraints.splitlines()
        ), "feature-implement's constraints must forbid handing the settle to the user"

    # --- evals-e2e-run: design_quality judges §5 Design language (R13) ---

    def test_design_quality_item_17_judges_design_language(self):
        rubric = design_quality_rubric()
        item = re.search(r"^17\. \*\*Design language \(§5\)\*\*.*$", rubric, re.MULTILINE)
        assert item, "design_quality has no item 17 judging §5 Design language"
        assert "DESIGN.md" in item.group(0)
        sync = re.search(r"^Items [\d, and]+ quote `feature-design`.*$", rubric, re.MULTILINE)
        assert sync, "design_quality: sync note not found"
        assert re.search(r"\b17\b", sync.group(0)), "the sync note never names item 17"

    def test_llm_design_items_assessed_matches_the_rubric(self):
        items = len(re.findall(r"^\d+\. \*\*", design_quality_rubric(), re.MULTILINE))
        llm = (REPO / "tests" / "test_rubric_llm.py").read_text()
        m = re.search(r'"design":\s*\{[^}]*"items_assessed":\s*(\d+)', llm)
        assert m, "test_rubric_llm.py: design items_assessed not found"
        assert int(m.group(1)) == items, (
            f"the LLM judge test expects {m.group(1)} design items; the rubric has {items}"
        )

    def test_flawless_design_fixture_carries_the_design_language_subsection(self):
        fixture = (REPO / "tests" / "fixtures" / "design-flawless.md").read_text()
        section_5 = self.span(fixture, "## 5. Design", "## 6.")
        assert "### Design language" in section_5, (
            "the flawless fixture must stay flawless under item 17"
        )
        assert "DESIGN.md" in section_5.split("### Design language", 1)[1].split("\n### ", 1)[0]

    # --- documentation (R18); the wiki sits outside the suite ---

    def test_claude_md_documents_design_language(self):
        text = (REPO / "CLAUDE.md").read_text()
        for name in (
            "design-language-update", "scripts/design_language.py",
            "templates/design-specimen.html", "DESIGN.md",
        ):
            assert name in text, f"CLAUDE.md never names {name}"
        assert "read again by `/feature-plan` and `/feature-implement`" not in text, (
            "plan and implement read the design, which cites the mockup — not the mockup"
        )

    def test_readme_introduces_the_skill(self):
        assert "/dev:design-language-update" in (REPO / "README.md").read_text()


class TestLessonsCaptureReminder:
    """lessons-capture reminds the user once a skill's log passes 50 lessons.

    The reminder lives in the writer, not in lessons-learn: capture runs at
    the end of every skill run, while inside lessons-learn the user is already
    doing what the reminder asks. Five things break silently under a casual
    edit: the banner's wording, its fence (unfenced, markdown reads a line of
    ``=`` as a heading underline and the banner collapses into one heading),
    the counting rule (a "no recommendation" entry is not a lesson), its being
    a message only (a question would stall every run at its last step), and
    the callers' half — the block reaches the user only if each caller carries
    it into its summary, which for feature-plan is all a subagent relays.
    """

    RULE = "=" * 47
    BANNER = (
        f"{RULE}\n"
        "You've got more than 50 lessons captured.\n"
        "Run lessons-learn skill to incorporate them.\n"
        f"{RULE}\n"
    )
    CALLERS = FEATURE_SKILLS + ("bug-fix",)

    def skill(self):
        return skill_text("lessons-capture")

    def step(self, n):
        text = self.skill()
        start, end = step_span(text, n)
        return text[start:end]

    def test_banner_is_verbatim_and_fenced(self):
        assert self.BANNER in fenced_blocks(self.step(4)), (
            "lessons-capture Step 4 must carry the reminder banner verbatim, "
            "in its own fenced block"
        )
        assert re.search(r"fenced code block", self.step(4)), (
            "lessons-capture must say the banner is printed fenced"
        )

    def test_counts_lessons_after_the_append(self):
        step = self.step(3)
        count = step.find("grep -c '^\\*\\*Observation:\\*\\*'")
        assert count != -1, "Step 3 never counts the entries carrying a recommendation"
        assert count > step.find("cat <<'EOF' >>"), (
            "the count must run after the append, or it misses the new entry"
        )
        assert re.search(r"no recommendation[^\n]*not counted", step, re.IGNORECASE), (
            "Step 3 must say a no-recommendation entry is not counted"
        )

    def test_fires_above_fifty_only(self):
        step = self.step(4)
        assert re.search(r"\*\*more than 50\*\*", step), (
            "Step 4 must fire the reminder at more than 50 lessons"
        )
        assert re.search(r"50 or fewer", step), (
            "Step 4 must say the reminder stays silent at 50 or fewer"
        )

    def test_reminder_is_a_message_only(self):
        constraints = self.skill().split("## Constraints (non-negotiable)")[1]
        bullet = re.search(r"^- \*\*The reminder is a message[^\n]*$", constraints, re.MULTILINE)
        assert bullet, "lessons-capture: no constraint making the reminder message-only"
        assert "AskUserQuestion" in bullet.group(0), (
            "the constraint must rule out AskUserQuestion by name"
        )

    def test_every_caller_carries_the_block_into_its_summary(self):
        for slug in self.CALLERS:
            assert "log-size reminder block" in skill_text(slug), (
                f"{slug} never says to paste lessons-capture's reminder block"
            )
        assert "log-size reminder block" in self.step(4), (
            "lessons-capture must name the block the way its callers do"
        )


class TestReleaseTypeContract:
    """release picks patch or minor itself when the user names no type.

    Left alone, every untyped /release is a patch and the minor number never
    moves. The skill therefore reads what the release contains and picks minor
    for a new feature or a large change. Six things break silently under a
    casual edit: the choice running before the version is read (the question
    shows both candidate versions) or after a file has changed (a dismissed
    question must leave nothing to undo); a typed type being second-guessed;
    major being picked without the user; the two minor signals; the single
    confirmation of a minor the skill picked, which is the one question a
    release run may ask; and its absence on a patch.
    """

    def skill(self):
        return skill_text("release")

    def step(self, n):
        text = self.skill()
        start, end = step_span(text, n)
        return text[start:end]

    def frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.skill(), re.DOTALL)
        assert m, "release: missing frontmatter"
        return m.group(1)

    def confirmation(self):
        parts = self.step(3).split("**Confirm a minor.**")
        assert len(parts) == 2, "release Step 3 has no `Confirm a minor.` paragraph"
        return parts[1]

    def test_steps_are_numbered_one_to_eleven(self):
        numbers = [int(n) for n in re.findall(r"^## Step (\d+) —", self.skill(), re.MULTILINE)]
        assert numbers == list(range(1, 12)), f"release steps out of sequence: {numbers}"

    def test_type_is_chosen_after_the_version_and_before_any_change(self):
        headings = re.findall(r"^## Step \d+ — (.+)$", self.skill(), re.MULTILINE)
        assert "Choose the release type" in headings, "release has no step choosing the type"
        choose = headings.index("Choose the release type")
        assert headings.index("Read the current version") < choose, (
            "the type is chosen after the version is read: the question shows both versions"
        )
        assert choose < headings.index("Update the version source(s)"), (
            "the type is chosen before any file changes, so a dismissed question leaves nothing to undo"
        )

    def test_a_typed_type_is_neither_assessed_nor_questioned(self):
        assert re.search(
            r"Exactly `major`, `minor` or `patch`[^\n]*skip the rest of this step", self.step(3)
        ), "release Step 3 must take a typed release type as given"

    def test_never_chooses_major(self):
        assert "Never choose `major`" in self.step(3), (
            "release must leave a major release to the user"
        )

    def test_reads_everything_the_release_contains(self):
        commands = "".join(fenced_blocks(self.step(3)))
        assert "git describe --tags --abbrev=0" in commands, (
            "release Step 3 must find the last release tag"
        )
        assert '"$BASE"..HEAD' in commands, "release Step 3 must read the commits since that tag"
        assert "--cached" in commands, (
            "release Step 3 must read what the release commit itself will carry"
        )

    def test_minor_needs_a_new_feature_or_a_large_change(self):
        step = self.step(3)
        for signal in ("**A new feature.**", "**A large change.**"):
            assert signal in step, f"release Step 3 lost its minor signal {signal}"
        assert "In doubt, `patch`" in step, "release Step 3 must resolve doubt to patch"

    def test_a_chosen_minor_is_confirmed_with_minor_recommended(self):
        confirm = self.confirmation()
        assert "AskUserQuestion" in confirm, "a chosen minor must be confirmed via AskUserQuestion"
        assert re.search(r"^- `Minor[^\n`]*\(Recommended\)`", confirm, re.MULTILINE), (
            "the confirmation's first option must be the recommended minor"
        )
        assert re.search(r"^- `Patch", confirm, re.MULTILINE), (
            "the confirmation must offer patch as the alternative"
        )
        assert re.search(r"^- `Minor.*?^- `Patch", confirm, re.MULTILINE | re.DOTALL), (
            "the recommended option comes first"
        )

    def test_a_patch_asks_nothing(self):
        assert "A `patch` choice asks nothing" in self.step(3), (
            "release must not question a patch it chose"
        )

    def test_an_unanswered_question_stops_before_any_change(self):
        assert re.search(
            r"dismissed or cannot be asked[^\n]*stop before changing anything", self.confirmation()
        ), "release must stop, not guess, when the confirmation goes unanswered"

    def test_frontmatter_allows_the_question_and_describes_the_choice(self):
        frontmatter = self.frontmatter()
        assert re.search(r"^  - AskUserQuestion$", frontmatter, re.MULTILINE), (
            "release: AskUserQuestion missing from allowed-tools"
        )
        description = re.search(r"^description:\s*(.+)$", frontmatter, re.MULTILINE).group(1)
        assert "minor" in description and "confirm" in description, (
            "release: the description must say it picks the type and confirms a minor"
        )

    def test_notes_name_the_one_question_a_release_may_ask(self):
        notes = self.skill().split("## Notes")[1]
        assert "Step 3" in notes and "never questioned" in notes, (
            "release Notes must carve Step 3's confirmation out of the no-prompts rule"
        )

    def test_report_states_the_type_and_why(self):
        report = fenced_blocks(self.step(11))[0]
        assert re.search(r"^  - <Major\|Minor\|Patch> release — ", report, re.MULTILINE), (
            "release's report must state the release type and the reason for it"
        )

    def test_language_table_reference_follows_the_renumbering(self):
        adding = self.skill().split("## Adding a language")[1]
        assert "Step 1 table" in adding, (
            "`Adding a language` must point at the detection table's current step"
        )


class TestReleaseFirmwareSection:
    """release detects C/C++ firmware by a `version.h` header.

    Firmware repos (e.g. ESPHome components) carry their version as a string
    constant in a header, not in a manifest, so without this section the
    generic fallback stops with "No version manifest found". The detection row
    must sit above Generic, and the section must name the header as the
    version source.
    """

    def skill(self):
        return skill_text("release")

    def section(self):
        parts = self.skill().split("### C/C++ firmware")
        assert len(parts) == 2, "release has no `### C/C++ firmware` language section"
        return parts[1].split("\n### ")[0]

    def test_detection_row_sits_above_generic(self):
        table = self.step_one()
        rows = re.findall(r"^\| \*\*(.+?)\*\* \|", table, re.MULTILINE)
        assert "C/C++ firmware" in rows, "release Step 1 has no C/C++ firmware row"
        assert rows.index("C/C++ firmware") < rows.index("Generic"), (
            "the firmware row must be matched before the Generic fallback"
        )
        row = re.search(r"^\| \*\*C/C\+\+ firmware\*\* \|(.+)$", table, re.MULTILINE).group(1)
        assert "version.h" in row, "the firmware row must detect by a version.h header"

    def step_one(self):
        text = self.skill()
        start, end = step_span(text, 1)
        return text[start:end]

    def test_section_names_the_header_as_version_source(self):
        section = self.section()
        assert "**Version source(s)**" in section and "version.h" in section, (
            "the firmware section must name version.h as the version source"
        )
        for key in ("**Extra pre-commit steps**", "**Changelog policy**"):
            assert key in section, f"the firmware section must define {key}"



class TestReleaseFirmwareAssets:
    """release publishes the firmware binary with the tag.

    A firmware release is usable only once its binary exists: the owner
    uploads it to the device over the air. The C/C++ firmware section defines
    that binary as a release asset. The skill is generic, so publishing stays
    each project's choice: assets go out only for a repo that already publishes
    GitHub releases. Five things break silently under a casual edit: that
    opt-in; the build tool's version coming from one project's habits instead
    of the tool's own record; the binary being built from a working tree that
    holds uncommitted changes rather than from the tag; a binary that embeds
    secrets being published; and the report not saying whether a GitHub
    release was made.
    """

    def frontmatter(self):
        m = re.match(r"---\n(.*?)\n---\n", self.skill(), re.DOTALL)
        assert m, "release: missing frontmatter"
        return m.group(1)

    def skill(self):
        return skill_text("release")

    def section(self):
        parts = self.skill().split("### C/C++ firmware")
        assert len(parts) == 2, "release has no `### C/C++ firmware` language section"
        return parts[1].split("\n### ")[0]

    def step(self, n):
        text = self.skill()
        start, end = step_span(text, n)
        return text[start:end]

    def test_firmware_section_defines_its_assets(self):
        section = self.section()
        assert "**Release assets**" in section, "the firmware section must define **Release assets**"
        assert "uvx esphome@" in section, "the firmware section must build with a pinned ESPHome"
        assert ".esphome/storage/" in section and "esphome_version" in section, (
            "the firmware section must take ESPHome's version from ESPHome's own build record"
        )
        assert "firmware.ota.bin" in section, "the firmware section must name the OTA binary"

    def test_a_config_with_secrets_is_never_published(self):
        assert "!secret" in self.section(), (
            "the firmware section must refuse to publish a binary built from a config with secrets"
        )

    def test_push_step_builds_from_the_tag_and_publishes(self):
        step = self.step(10)
        assert "**Release assets.**" in step, "Step 10 must publish the language's release assets"
        assert "git worktree add --detach" in step, (
            "Step 10 must build from the tag, not from a working tree with uncommitted changes"
        )
        assert "gh release create" in step, "Step 10 must create the GitHub release"

    def test_assets_are_published_only_for_a_repo_that_publishes_releases(self):
        step = self.step(10)
        assert "gh release list" in step, (
            "Step 10 must publish assets only when the repo already has a GitHub release"
        )

    def test_description_names_no_build_system(self):
        description = re.search(r"^description: (.*)$", self.frontmatter(), re.MULTILINE).group(1)
        assert "ESPHome" not in description, "the generic skill's description must not name one build system"

    def test_report_says_whether_a_release_was_published(self):
        assert re.search(r"^  - GitHub release vX\.Y\.Z", self.step(11), re.MULTILINE), (
            "release's report must name the GitHub release and its assets"
        )

class TestRunProgressContract:
    """feature-storm, feature-design, feature-plan, feature-implement and
    bug-fix all write one live progress file through scripts/run_progress.py,
    each run under the id `init` gave it. Each skill names the calls and when
    they fire; the script owns the file and, for the four step skills, the
    step list. Nothing else forces the two to agree on subcommands, flags,
    status words, step ids and the run handle, or forces every exit to close
    the run.
    """

    SCRIPT = REPO / "scripts" / "run_progress.py"
    CALL_RE = r"PROGRESS (init|stage|enter|update|finish|job)\b([^`\n]*)"
    FINISH_HALTED = "PROGRESS finish --run <progress_run> --outcome halted"
    FINISH_COMPLETED = "PROGRESS finish --run <progress_run> --outcome completed"
    INIT_PRINTS = "It prints `run-progress: <run id> <path>`"
    LOCATE = (
        "`<base>/../../scripts/run_progress.py` from this skill's announced base directory "
        'first, else `find ~ -path "*dev-skills*/scripts/run_progress.py" 2>/dev/null`'
    )
    STEP_SKILLS = ("feature-storm", "feature-design", "feature-plan", "bug-fix")
    SKILLS = (*STEP_SKILLS, "feature-implement")
    CHAIN_STEP_SKILLS = ("feature-storm", "feature-design", "feature-plan")

    def module(self):
        from scripts import run_progress

        return run_progress

    def calls(self, slug):
        return re.findall(self.CALL_RE, skill_text(slug))

    @staticmethod
    def step_section(text, step_id):
        start = re.search(rf"^#{{2,3}} Step {re.escape(step_id)} —", text, re.MULTILINE)
        assert start, f"no `## Step {step_id}` heading"
        nxt = re.search(r"^#{2,3} Step \S+ —", text[start.end():], re.MULTILINE)
        return start.start(), start.end() + nxt.start() if nxt else len(text)

    def init_at(self, slug):
        text = skill_text(slug)
        inits = [rest for command, rest in self.calls(slug) if command == "init"]
        assert len(inits) == 1, f"{slug}: expected one `PROGRESS init`, found {len(inits)}"
        assert f"--skill {slug}" in inits[0], f"{slug}: init does not name its own skill"
        at = re.search(r"--at (\S+)", inits[0])
        return text, inits[0], at.group(1) if at else None

    # --- every skill ------------------------------------------------------

    def test_each_skill_locates_and_runs_the_script(self):
        assert self.SCRIPT.exists()
        for slug in self.SKILLS:
            text = skill_text(slug)
            assert "scripts/run_progress.py" in text, slug
            assert self.LOCATE in text, f"{slug}: the script is located some other way"
            assert "<config-dir>/dev-skills/progress/progress.json" in text, slug

    def test_each_skill_records_its_run_id_and_names_it_on_every_call(self):
        for slug in self.SKILLS:
            text = skill_text(slug)
            assert self.INIT_PRINTS in text, f"{slug}: init's output is described some other way"
            assert "`<progress_run>`" in text, slug
            for command, rest in self.calls(slug):
                # A bare `PROGRESS finish` or `PROGRESS stage …` in prose names a
                # call made elsewhere; only a call with arguments is checked.
                if command != "init" and rest.strip() and not rest.strip().startswith("…"):
                    assert rest.startswith(" --run <progress_run>"), (
                        f"{slug}: `PROGRESS {command}{rest}` does not name its run first"
                    )

    def test_every_flag_a_skill_passes_exists_in_the_script(self):
        source = self.SCRIPT.read_text()
        known = set(re.findall(r'"(--[a-z][a-z-]*)"', source))
        known |= {f"--{name.replace('_', '-')}" for name in self.module().COUNTS}
        for slug in self.SKILLS:
            for command, rest in self.calls(slug):
                rest = re.sub(r"\$\([^)]*\)", "", rest)  # a `$(git …)` value is not a flag
                for flag in re.findall(r"(?<![\w-])--[a-z][a-z-]*", rest):
                    assert flag in known, (
                        f"{slug}: `PROGRESS {command}` passes {flag}, which the script lacks"
                    )

    def test_status_phase_and_outcome_words_match_the_script(self):
        rp = self.module()
        for slug in self.SKILLS:
            text = skill_text(slug)
            for word in re.findall(r"--status ([a-z]+)", text):
                assert word in rp.STAGE_STATUSES, (slug, word)
            for word in re.findall(r"--phase ([a-z]+)", text):
                assert word in rp.PHASES, (slug, word)
            for word in re.findall(r"--outcome ([a-z]+)", text):
                assert word in rp.OUTCOMES, (slug, word)

    def test_the_constraint_keeps_tracking_out_of_the_way(self):
        for slug in self.SKILLS:
            bullet = re.search(r"^- \*\*Progress is tracked.*$", skill_text(slug), re.MULTILINE)
            assert bullet, f"{slug}: no progress constraint"
            for part in ("scripts/run_progress.py", "never by hand", "PROGRESS finish"):
                assert part in bullet.group(0), (slug, part)

    # --- the step skills --------------------------------------------------

    def test_step_skills_enter_steps_and_never_record_stages(self):
        for slug in self.STEP_SKILLS:
            used = {command for command, _ in self.calls(slug)}
            assert {"init", "enter", "finish"} <= used <= {"init", "enter", "finish", "job"}, (
                slug, used)

    def test_every_planned_step_is_one_of_the_skills_headings(self):
        plans = self.module().STEP_PLANS
        assert set(plans) == set(self.STEP_SKILLS)
        for slug in self.STEP_SKILLS:
            text = skill_text(slug)
            for step_id, _, _ in plans[slug]:
                assert re.search(rf"^#{{2,3}} Step {step_id} —", text, re.MULTILINE), (
                    f"{slug}: the script plans Step {step_id}, which the skill does not have"
                )

    def test_init_opens_the_file_no_later_than_its_first_tracked_step(self):
        ids_of = {slug: [s[0] for s in steps] for slug, steps in self.module().STEP_PLANS.items()}
        for slug in self.STEP_SKILLS:
            text, init, at = self.init_at(slug)
            assert at in ids_of[slug], f"{slug}: `--at {at}` is not a planned step"
            where = text.index("PROGRESS init")
            opened_in = [i for i in ids_of[slug] if self.step_section(text, i)[0] <= where]
            assert opened_in and ids_of[slug].index(opened_in[-1]) <= ids_of[slug].index(at), (
                f"{slug}: init runs after Step {at} has begun"
            )

    def test_every_later_step_is_entered_in_its_own_section(self):
        plans = self.module().STEP_PLANS
        for slug in self.STEP_SKILLS:
            text, _, at = self.init_at(slug)
            ids = [s[0] for s in plans[slug]]
            for step_id in ids[ids.index(at) + 1:]:
                start, end = self.step_section(text, step_id)
                call = f"PROGRESS enter --run <progress_run> --step {step_id}"
                assert call in text[start:end], f"{slug}: Step {step_id} is never entered"
            for entered in re.findall(r"PROGRESS enter --run <progress_run> --step (\d{1,2}[a-z]?)`",
                                      text):
                assert entered in ids, f"{slug}: enters Step {entered}, which is not planned"

    def test_chain_step_skills_close_the_file_before_the_usage_report(self):
        for slug in self.CHAIN_STEP_SKILLS:
            text = skill_text(slug)
            last = max(int(n) for n in re.findall(r"^## Step (\d+) —", text, re.MULTILINE))
            start, end = step_span(text, last)
            finish = text.find(self.FINISH_COMPLETED, start, end)
            report = re.search(r"^\*\*Report the run usage\.\*\*", text[start:end], re.MULTILINE)
            assert finish != -1, f"{slug}: the final step never closes the progress file"
            assert finish < start + report.start(), (
                f"{slug}: close the progress file before the usage report and the hand-over"
            )

    def test_bug_fix_closes_the_file_in_its_final_step(self):
        text = skill_text("bug-fix")
        start, end = step_span(text, 10)
        assert self.FINISH_COMPLETED in text[start:end]

    def test_plan_closes_halted_on_blocked_and_briefs_its_subagent(self):
        text = skill_text("feature-plan")
        start, end = step_span(text, 2)
        step2 = text[start:end]
        blocked = step2[step2.index("If the message starts with `BLOCKED:`"):]
        assert self.FINISH_HALTED in blocked.split("\n", 1)[0], (
            "feature-plan: a BLOCKED: halt leaves the progress file running"
        )
        assert re.search(r"^- \*\*Progress\*\* — ", step2, re.MULTILINE), (
            "feature-plan: the brief has no Progress bullet, so Steps 3–10 go unrecorded"
        )

    # --- feature-implement ------------------------------------------------

    def test_implement_records_stages_and_never_enters_steps(self):
        used = {command for command, _ in self.calls("feature-implement")}
        assert used == {"init", "stage", "update", "finish", "job"}, used

    def test_implement_opens_the_file_in_step_2(self):
        text, _, at = self.init_at("feature-implement")
        assert at is None
        start, end = step_span(text, 2)
        assert "PROGRESS init" in text[start:end]

    def test_implement_early_exits_close_the_file_halted(self):
        text = skill_text("feature-implement")
        for anchor in ("Tests already failing", "## Step 6 —"):
            where = text.index(anchor)
            assert self.FINISH_HALTED in text[where : where + 4000], (
                f"feature-implement: the early exit at {anchor!r} leaves the progress file running"
            )

    def test_implement_final_step_closes_the_file_before_the_usage_report(self):
        text = skill_text("feature-implement")
        last = max(int(n) for n in re.findall(r"^## Step (\d+) —", text, re.MULTILINE))
        start, end = step_span(text, last)
        finish = text.find("PROGRESS finish --run <progress_run> --outcome", start, end)
        report = re.search(r"^\*\*Report the run usage\.\*\*", text[start:end], re.MULTILINE)
        assert finish != -1, "the final step never closes the progress file"
        assert finish < start + report.start(), (
            "close the progress file before the usage report, so the cycle report stays last"
        )

    def test_implement_subagents_record_their_own_stages(self):
        text = skill_text("feature-implement")
        contract = text[text.index("#### Subagent contract"):text.index("#### Parallel addendum")]
        assert re.search(r"^- \*\*Progress\*\* — ", contract, re.MULTILINE), (
            "the subagent contract has no Progress bullet, so delegated stages go unrecorded"
        )
        invariant = re.search(r"run-invariant ones — (.*?) — once", contract)
        assert invariant and "Progress" in invariant.group(1)
        addendum = text[text.index("#### Parallel addendum"):text.index("### 5a.")]
        workspace = re.search(r"^- \*\*Workspace\*\* — .*$", addendum, re.MULTILINE).group(0)
        assert "<progress_run>" in workspace, (
            "a parallel subagent may not touch paths outside its worktree unless named"
        )

    def test_implement_jobs_keep_the_commands_exit_status(self):
        bullet = re.search(r"^- \*\*Progress is tracked.*$", skill_text("feature-implement"),
                           re.MULTILINE)
        assert "exit status" in bullet.group(0)

    @staticmethod
    def _line(text, lead):
        """The whole line that starts with `lead`, or None."""
        found = re.search(rf"^{re.escape(lead)}.*$", text, re.MULTILINE)
        return found.group(0) if found else None

    @staticmethod
    def _item(section, n):
        """Numbered list item `n.`, up to item `n + 1.`, sub-bullets included."""
        start = section.index(f"\n{n}. ")
        return section[start:section.index(f"\n{n + 1}. ", start)]

    def test_implement_anchors_stages_waiting_on_a_gate(self):
        text = skill_text("feature-implement")
        start, end = step_span(text, 2)
        blocked = [rest for command, rest in re.findall(self.CALL_RE, text[start:end])
                   if command == "stage" and "--status blocked" in rest]
        assert any("--status blocked --after <k> --note" in rest for rest in blocked), (
            "Step 2 has no call recording a dependent with --after <k>"
        )
        assert any("--status blocked --note" in rest and "--after" not in rest
                   for rest in blocked), "Step 2 has no call recording a gate without --after"
        start, end = step_span(text, 4)
        step4 = text[start:end]
        for phrase in ("--after <k>", "highest-numbered", "**gate**", "**dependent**",
                       "gets no `--after`"):
            assert phrase in step4, f"Step 4 never names {phrase!r}"

    def test_implement_marks_parallel_batches_after_the_strategy_line(self):
        text = skill_text("feature-implement")
        section = text[text.index("### Resolving the execution strategy"):
                       text.index("#### Parallel batches")]
        strategy = section.index("PROGRESS update --run <progress_run> --phase stages --strategy")
        mark = re.compile(
            r"PROGRESS stage --run <progress_run> --stage [^`]*--batch <K> --mode parallel")
        found = mark.search(section, strategy)
        assert found, "no parallel mark after the strategy line is recorded"
        assert "--status" not in found.group(0), "the parallel mark must not set a status"
        para = section[section.rfind("\n\n", 0, found.start()):
                       section.find("\n\n", found.end())]
        for phrase in ("never named", "done", "blocked", "Direct"):
            assert phrase in para, f"the parallel-mark paragraph never names {phrase!r}"

    def test_implement_keeps_the_marks_true(self):
        text = skill_text("feature-implement")
        lead = "**Keep the marks true.**"
        assert lead in text, "no **Keep the marks true.** paragraph"
        start = text.index(lead)
        end = text.index("\n**", start)
        assert text.index("#### Parallel batches") < start < end < text.index("#### Serial units")
        para = text[start:end]
        for part in ("PROGRESS stage --run <progress_run> --stage <list> --mode serial",
                     "PROGRESS stage --run <progress_run> --stage <N> --status pending --rebuilt",
                     "rejected launch", "demoted", "worktree cannot be created",
                     "stop building in parallel",
                     "landing check", "cherry-pick conflict", "red partial"):
            assert part in para, f"**Keep the marks true** never names {part!r}"
        serial = text[text.index("#### Serial units"):text.index("#### Parallel batch procedure")]
        batch = text[text.index("#### Parallel batch procedure"):
                     text.index("#### Subagent contract")]
        sites = {
            "the shrink rule": self._line(text, "**Shrink the next unit"),
            "Serial units item 4": self._item(serial, 4),
            "batch procedure item 2": self._item(batch, 2),
            "batch procedure item 5": self._item(batch, 5),
            "batch procedure item 6": self._item(batch, 6),
        }
        for site, body in sites.items():
            assert body and "Keep the marks true" in body, (
                f"{site} never points at **Keep the marks true**"
            )

    def test_field_only_calls_carry_no_status(self):
        forms = (
            r"^ --run <progress_run> --stage <[^>]+> --batch <K> --mode parallel$",
            r"^ --run <progress_run> --stage <[^>]+> --mode serial$",
        )
        seen = set()
        for command, rest in self.calls("feature-implement"):
            # A call whose arguments start with `…` is prose naming a call made elsewhere.
            if command != "stage" or rest.strip().startswith("…") or "--status" in rest:
                continue
            matched = [form for form in forms if re.match(form, rest)]
            assert matched, f"`PROGRESS stage{rest}` sets no status and is not a mark"
            seen.update(matched)
        assert seen == set(forms), f"missing mark forms: {set(forms) - seen}"

    def test_only_a_refused_after_is_retried(self):
        text = skill_text("feature-implement")
        for lead in ("- **Never blocks the run.**", "- **Progress is tracked"):
            line = self._line(text, lead)
            assert line, f"feature-implement: no {lead!r} bullet"
            for part in ("`--after`", "once more"):
                assert part in line, f"feature-implement: {lead!r} never names {part!r}"
        for slug in self.STEP_SKILLS:
            text = skill_text(slug)
            never = self._line(text, "- **Never blocks the run.**")
            assert "never retried or investigated" in never, slug
            for line in (never, self._line(text, "- **Progress is tracked")):
                assert "--after" not in line, f"{slug}: a step skill retries an --after call"

    def test_subagents_never_mark(self):
        # Guard: marking is the main agent's alone; stage executors only record
        # their own start and commit.
        text = skill_text("feature-implement")
        contract = text[text.index("#### Subagent contract"):text.index("#### Parallel addendum")]
        progress = self._line(contract, "- **Progress** — ")
        addendum = text[text.index("#### Parallel addendum"):text.index("### 5a.")]
        for body in (progress, addendum):
            for flag in ("--after", "--rebuilt", "--mode serial"):
                assert flag not in body, f"a stage executor is told to pass {flag}"

    def test_claude_md_documents_the_stage_marks(self):
        # The wiki is outside the suite's reach; CLAUDE.md is not.
        text = (REPO / "CLAUDE.md").read_text()
        entries = {
            "run_progress.py": ("- `scripts/run_progress.py` — ",
                                ("`after`", "`rebuilt`", "--after", "--rebuilt", "field-only")),
            "feature-implement": ("- **`feature-implement`** —",
                                  ("--after", "--mode parallel", "--mode serial", "--rebuilt")),
        }
        for name, (lead, phrases) in entries.items():
            line = self._line(text, lead)
            assert line, f"CLAUDE.md has no {name} entry"
            for phrase in phrases:
                assert phrase in line, f"CLAUDE.md's {name} entry never names {phrase!r}"
