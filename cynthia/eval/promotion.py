"""Current user-approved acceptance rules; historical raw reports stay immutable."""
def cynthia_failures(record):
 return {key:record.get(source,0) for key,source in [('crashes','cynthia_process_crashes' if 'cynthia_process_crashes' in record else 'crashes'),('timeouts','candidate_decision_timeouts'),('choice_errors','choice_errors'),('budget_overruns','candidate_budget_overruns')]}

def evaluate_external(record):
 failures=cynthia_failures(record);valid=bool(record.get('complete') and record.get('games',0)>=400 and record.get('paired_seeds') and record.get('sides_swapped') and record.get('source_unchanged') and record.get('equal_compute_verified') and not any(failures.values()))
 score=record.get('score');ci=record.get('ci95_paired') or [0,1]
 return {'cynthia_failures':failures,'opponent_failures_informational':record.get('opponent_search_failure_attempts',0),'cynthia_zero_failure_pass':not any(failures.values()),'valid_400_game_evidence':valid,'floor_reached':valid and .47<=score<=.53,'better_than_foulplay':valid and score>=.55 and ci[0]>.5,'damage_exact_rate_is_gate':False,'opponent_failures_count_against_cynthia':False}
