FEATURE_COLUMNS = [
    "tab_switch_per_question",
    "focus_loss_per_question",
    "avg_active_question_time_sec",
    "idle_time_ratio",
    "answer_change_per_question",
    "navigation_backtracks_per_question",
    "question_visit_ratio",
    "rapid_answer_ratio",
    "copy_event_per_question",
    "paste_event_per_question",
    "completion_time_ratio",
]

METADATA_COLUMNS = [
    "participant_group_id",
    "scenario_group_id",
    "data_origin",
    "label",
]

POSITIVE_CLASS = 1  # simulated_suspicious proxy label
