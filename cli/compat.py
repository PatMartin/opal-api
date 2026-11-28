"""Compatibility aliases (migration step 8).

Derived commands are canonical. This module declares the *spelling*
aliases preserved by the approved comparison review: names that
existed in baseline bindings or public docs but are not derivable.
Aliases never change dispatch, bindings, or serialization — they are
parse-level conveniences in reusable CLI code, not OpenAPI metadata
and not per-operation dispatch maps.

All alias layers are currently empty: the CLI surface is the derived
canonical vocabulary only. Entries can be re-added here if a future
review approves new compatibility obligations.
"""

# full-tail aliases identical on every service (kernel-level names)
UNIVERSAL_TAIL_ALIASES = {}

# group-path aliases: "config setting list" -> "config-setting list" etc.
UNIVERSAL_GROUP_ALIASES = {}

# documented per-service spellings preserved as aliases
SERVICE_TAIL_ALIASES = {}

# baseline within-group command alias: `task create` -> `task add`
SERVICE_COMMAND_ALIASES = {}

# universal input-flag aliases: baseline used --in/--out for local
# file conveniences
INPUT_FLAG_ALIASES = {}

# every group also answers to its plural ('engines list' on yolo)
PLURAL_GROUP_ALIASES = False


def plural(name):
    if name.endswith("s"):
        return name
    if name.endswith("y"):
        return name[:-1] + "ies"
    if name.endswith(("s", "x", "ch", "sh")):
        return name + "es"
    return name + "s"


def resolve_aliases(bound, token):
    """[(alias_tail, BoundCommand)] — every alias spelling that maps to
    a registered derived command for this service."""
    by_tail = {bc.command.tail: bc for bc in bound}
    out = []

    def add(alias_tail, target_tail):
        bc = by_tail.get(target_tail)
        if bc is not None:
            out.append((alias_tail, bc))

    for alias, target in UNIVERSAL_TAIL_ALIASES.items():
        add(alias, target)
    for alias, target in SERVICE_TAIL_ALIASES.get(token, {}).items():
        add(alias, target)
    # group-path aliases: any command under the group
    for bc in bound:
        tail = bc.command.tail
        for alias_grp, target_grp in UNIVERSAL_GROUP_ALIASES.items():
            if tail.startswith(target_grp + " "):
                out.append((alias_grp + tail[len(target_grp):], bc))
        for grp_alias, cmds in SERVICE_COMMAND_ALIASES.get(
                token, {}).items():
            if bc.command.group == grp_alias:
                for a, t in cmds.items():
                    if bc.command.command == t:
                        out.append((f"{grp_alias} {a}", bc))
    if PLURAL_GROUP_ALIASES:
        for bc in bound:
            g = bc.command.group
            if g:
                p = plural(g)
                if p != g:
                    out.append((f"{p} {bc.command.command}", bc))
    # dedupe, aliases never shadow a canonical tail
    seen, final = set(), []
    canonical = set(by_tail)
    for a, bc in out:
        if a not in seen and a not in canonical:
            seen.add(a)
            final.append((a, bc))
    return final
