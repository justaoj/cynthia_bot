"""Legal singles choices derived exclusively from a private Showdown request."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    command: str
    move_id: str = ""


def legal_actions(request: dict) -> list[Action]:
    if not request or request.get("wait"):
        return []
    if request.get("teamPreview"):
        return [Action("team " + "".join(str(i + 1) for i in range(len(request["side"]["pokemon"]))))]
    team = request.get("side", {}).get("pokemon", [])
    active = (request.get("active") or [{}])[0] or {}
    force = any(request.get("forceSwitch", []))
    revive = any(p.get("reviving") for p in team)
    actions = []
    if not force:
        for i, move in enumerate(active.get("moves", []), 1):
            if not move.get("disabled") and move.get("pp", 1) > 0:
                actions.append(Action(f"move {i}", move.get("id", "")))
                if active.get("canTerastallize"):
                    actions.append(Action(f"move {i} terastallize", move.get("id", "")))
    if force or not active.get("trapped"):
        for i, pokemon in enumerate(team, 1):
            fainted = pokemon.get("condition", "").endswith(" fnt")
            if not pokemon.get("active") and (fainted if revive else not fainted):
                actions.append(Action(f"switch {i}"))
    return actions
