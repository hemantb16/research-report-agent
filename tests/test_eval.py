from eval.evaluate import claim_stats, compare_times


def test_claim_stats_counts_only_valid_unflagged_claims():
    state = {
        "findings": [{"sources": [{"id": 1}, {"id": 2}]}],
        "issues": [{"claim": "flagged", "reason": "x"}],
        "report": {"summary": [{"text": "ok", "sources": [1]}],
                   "sections": [{"claims": [{"text": "none", "sources": []},
                                            {"text": "bad id", "sources": [9]},
                                            {"text": "flagged", "sources": [2]}]}]},
    }
    assert claim_stats(state) == (1, 4)


def test_compare_times_reports_real_difference_either_way():
    rows = compare_times({1: 600.0, 2: 1800.0}, {1: 20.0, 2: 15.0, 3: 10.0})
    assert rows == [
        {"id": 1, "manual_min": 20.0, "agent_min": 10.0, "difference_min": 10.0, "agent_share_of_manual": 0.5},
        {"id": 2, "manual_min": 15.0, "agent_min": 30.0, "difference_min": -15.0, "agent_share_of_manual": 2.0},
    ]
