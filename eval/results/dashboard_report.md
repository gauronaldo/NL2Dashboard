# Dashboard evaluation report

Run at 2026-11-22T13:46:29.204100+00:00

The cases below use test doubles where indicated. They do not establish live-model quality.

| Scenario | Expected outcome | Actual outcome |
|---|---|---|
| eval.test_live_dashboard::test_mocked_dashboard_scenario | All scenario assertions pass | Passed |
| eval.test_live_dashboard::test_mocked_constraint_cases[ambiguous-revenue] | All scenario assertions pass | Passed |
| eval.test_live_dashboard::test_mocked_constraint_cases[unsupported-customer] | All scenario assertions pass | Passed |
| eval.test_live_dashboard::test_mocked_constraint_cases[english-unsupported-customer] | All scenario assertions pass | Passed |
| eval.test_live_dashboard::test_mocked_constraint_cases[conflicting-regions] | All scenario assertions pass | Passed |
| eval.test_live_dashboard::test_mocked_constraint_cases[preserve-quarter] | All scenario assertions pass | Passed |
| tests.test_agents.test_semantic_turn_cases::test_unsupported_constraint_does_not_disappear_during_clarification | All scenario assertions pass | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[named-kpi] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[id-in-text] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[guided-filters] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[guided-change-kpi] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[all-year] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[all-regions] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[chart] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[literal-title] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[two-regions] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[two-quarters] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[invalid-quarter] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[invalid-id] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[conflicting-kpi] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_semantic_turn_matrix[choose-id] | The interpreted metric, filters and clarification match the scenario | Passed |
| tests.test_agents.test_semantic_turn_cases::test_duplicate_display_labels_select_exact_confirmed_id | An ambiguous label resolves to the selected metric ID | Passed |
| tests.test_agents.test_semantic_turn_cases::test_clarifying_two_conflicts_preserves_other_fields | Clarifying multiple conflicts preserves the remaining fields | Passed |
| tests.test_agents.test_semantic_llm::test_llm_turn_and_refinement_use_validated_planner | A model proposal creates a plan and the follow-up retains its metric while applying the northern region | Passed |
| tests.test_agents.test_semantic_llm::test_llm_failure_returns_error | A provider failure returns an error | Passed |
| tests.test_agents.test_semantic_llm::test_project_grouping_survives_region_refinement | The region refinement retains the project grouping | Passed |
| tests.test_agents.test_semantic_llm::test_unsupported_constraint_in_initial_model_output_is_rejected | An unsupported customer constraint is rejected | Passed |
| tests.test_agents.test_semantic_llm::test_rejects_omitted_original_constraints | All scenario assertions pass | Passed |
| tests.test_agents.test_semantic_llm::test_rejects_model_changing_explicit_kpi | All scenario assertions pass | Passed |
| tests.test_agents.test_semantic_llm::test_uncertain_translation_requires_confirmation_before_preview | All scenario assertions pass | Passed |
| tests.test_agents.test_semantic_llm::test_translation_cannot_add_conflicting_scope | All scenario assertions pass | Passed |
| tests.test_agents.test_semantic_llm::test_unverified_translation_cannot_store_incomplete_clarification | All scenario assertions pass | Passed |
| tests.test_agents.test_semantic_llm::test_invalid_input_is_rejected_before_model_call | All scenario assertions pass | Passed |
| tests.test_services.test_dashboard_postgres::test_postgres_seed_metrics[booking_value-None-None-9600] | The result matches the expected seeded metric total | Passed |
| tests.test_services.test_dashboard_postgres::test_postgres_seed_metrics[collected_cash-Q2-Mi\u1ec1n B\u1eafc-1300] | The result matches the expected seeded metric total | Passed |
| tests.test_services.test_dashboard_postgres::test_postgres_seed_metrics[collected_cash-Q3-Mi\u1ec1n B\u1eafc-1000] | The result matches the expected seeded metric total | Passed |
| tests.test_services.test_dashboard_postgres::test_postgres_seed_metrics[booking_count-Q2-Mi\u1ec1n B\u1eafc-1] | The result matches the expected seeded metric total | Passed |
| tests.test_services.test_dashboard_postgres::test_region_guard_runs_before_warehouse | The region guard rejects unauthorized scope before querying | Passed |
| tests.test_services.test_dashboard_postgres::test_cost_limit | The warehouse cost limit rejects an expensive query | Passed |
| tests.test_services.test_dashboard_postgres::test_postgres_reader_permissions | The warehouse reader has restricted permissions | Passed |
| tests.test_api.test_workspace::test_project_grouping_refinement_and_approval | The refined project totals match PostgreSQL and become visible only after approval | Passed |
| tests.test_api.test_workspace::test_cash_by_quarter_from_free_text_matches_postgres | The generated and refined cash totals match PostgreSQL | Passed |
| tests.test_api.test_workspace::test_guided_conflict_persists_without_query_or_version_change | A conflicting request requires clarification without changing the version | Passed |
| tests.test_api.test_workspace::test_existing_filtered_draft_keeps_its_dimension_when_refined | Refinement preserves the existing dimension filter | Passed |
| tests.test_api.test_workspace::test_workspace_permissions_and_versions | Workspace access and approval respect roles and versions | Passed |

## Live-model scenario

Exit code: 0

```text
Live evaluation {"model_calls": 2, "expected": {"H\u00e0 N\u1ed9i Riverside": 3}, "actual": {"H\u00e0 N\u1ed9i Riverside": 3.0}}
.{"case": "ambiguous-revenue", "expected": "clarification", "actual": {"status": "clarification", "question": "B\u1ea1n mu\u1ed1n xem KPI n\u00e0o?", "options": ["Gi\u00e1 tr\u1ecb \u0111\u1eb7t mua", "Ti\u1ec1n \u0111\u00e3 thu"], "choices": [{"id": "booking_value", "label": "Gi\u00e1 tr\u1ecb \u0111\u1eb7t mua"}, {"id": "collected_cash", "label": "Ti\u1ec1n \u0111\u00e3 thu"}], "pending": {"metric": null, "region": "Mi\u1ec1n B\u1eafc", "quarter": null, "chart": "bar", "title": null, "dimension_name": null, "dimension_value": null, "dimension_ref": null, "group_by": null, "conflicts": {"metric": ["booking_value", "collected_cash"]}}}}
.{"case": "unsupported-customer", "expected": "blocked", "actual": {"status": "error", "message": "Ch\u01b0a hi\u1ec3u y\u00eau c\u1ea7u. H\u00e3y ch\u1ecdn KPI ho\u1eb7c n\u00eau r\u00f5 thay \u0111\u1ed5i."}}
.{"case": "english-unsupported-customer", "expected": "blocked", "actual": {"status": "error", "message": "KPI n\u00e0y kh\u00f4ng c\u00f3 chi\u1ec1u l\u1ecdc. H\u00e3y b\u1ecf l\u1ecdc chi\u1ec1u ho\u1eb7c ch\u1ecdn KPI kh\u00e1c."}}
.{"case": "conflicting-regions", "expected": "blocked", "actual": {"status": "clarification", "question": "B\u1ea1n mu\u1ed1n xem khu v\u1ef1c n\u00e0o?", "options": ["Mi\u1ec1n B\u1eafc", "Mi\u1ec1n Nam"], "pending": {"metric": "collected_cash", "region": null, "quarter": null, "chart": "bar", "title": null, "dimension_name": null, "dimension_value": null, "dimension_ref": null, "group_by": null, "conflicts": {"region": ["Mi\u1ec1n B\u1eafc", "Mi\u1ec1n Nam"]}}}}
.{"case": "preserve-quarter", "expected": "preserve-quarter", "actual": {"status": "ready", "plan": {"metric": "collected_cash", "region": "Mi\u1ec1n B\u1eafc", "quarter": "Q2", "chart": "bar", "title": "Ti\u1ec1n \u0111\u00e3 thu", "dimension_value": null, "dimension_ref": null, "group_by": null}}}
.
6 passed in 13.07s

D:\docs\doc.academic\vinuni\P-149\.venv\Lib\site-packages\pytest_asyncio\plugin.py:306: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.
The event loop scope for asynchronous fixtures will default to the fixture scope. Future versions of pytest-asyncio will default the loop scope for asynchronous fixtures to "function" scope. Set the default fixture loop scope explicitly in order to avoid unexpected behavior in the future. Valid fixture loop scopes are: "function", "class", "module", "package", "session". Set it to "fixture-scope" to keep the current behavior.

  warnings.warn(PytestDeprecationWarning(_DEFAULT_FIXTURE_LOOP_SCOPE_UNSET))

```

Pytest exit code: 0
