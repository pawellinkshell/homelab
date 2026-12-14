#!/usr/bin/env python3
"""Codex PreToolUse hook (HOM-714): on the owner's laptop Codex reaches pve and ASUS only
with `ssh pve-op <op>`, and reaches no CT 103 (HOM-757).

Claude Code asks the owner before lane 3 (managed `ask` rule); Codex has no such rule and runs
as the same user, so the lane 2/3 keys are readable by it. This hook reads the shell command and
exits 2 (deny) for ssh/scp/sftp/rsync to those hosts by any route other than plain pve-op, and
for any mention of the lane key files. Applications (`docker`, `krytyczne`) stay open. It also
denies ssh to CT 103, any mention of the laptop's CT 103 key and running `handoff`: a handoff
delegates over ssh from inside the script and would start a session in CT 103 with permissions
this guard does not limit. `pr-review`, `automerge` and `wdroz.py` stay allowed.

A guardrail against mistakes, not a security boundary: a script that opens the connection
itself is not seen here. Installed root-owned in /etc/codex/hooks (README.md).
"""
import json
import os
import re
import shlex
import socket
import sys

HOSTS = {"pve", "pve-ask", "asus", "asus-ask", "pbs", "ct103", "claude"}
ADDRESSES = {"192.168.51.10", "192.168.51.14", "192.168.51.15"}
KEY_NAMES = {"id_ed25519_hosts": "the lane 2/3 key files belong to Claude Code and the owner",
             "id_ed25519_ct103": "the CT 103 key belongs to Claude Code and the owner"}
HANDOFF = {"handoff", "handoff-par"}
SSH_FAMILY = {"ssh", "scp", "sftp", "rsync", "sshfs", "ssh-copy-id", "autossh", "mosh"}
SHELLS = {"bash", "sh", "dash", "zsh"}
PREFIXES = {"sudo", "env", "command", "exec", "nohup", "time", "nice", "setsid", "stdbuf",
            "timeout", "xargs", "then", "do", "else", "elif", "if", "while", "until", "!", "{"}
SSH_VALUE_OPTS = set("BbcDEeFIiJLlmOoPpQRSWw")


class Denied(Exception):
    pass


def host_of(word):
    """Host part of a destination: [ssh://][user@]host[:port or path], domain dropped."""
    word = word.lower()
    word = word.split("://", 1)[-1].rsplit("@", 1)[-1]
    word = re.split(r"[:/]", word.strip("[]"), maxsplit=1)[0].strip("[]")
    word = word.rstrip(".")
    if re.fullmatch(r"(0x[\da-f]+|\d+)(\.(0x[\da-f]+|\d+)){0,3}", word):
        try:  # ssh takes 3232248586 or 0xc0a8330a for 192.168.51.10
            return socket.inet_ntoa(socket.inet_aton(word))
        except OSError:
            return word
    return word.split(".", 1)[0]


def protected(word):
    host = host_of(word)
    return host in HOSTS or host in ADDRESSES


def scan(text):
    """Split shell text into (segments of words, nested command texts). Quote aware: text in
    single quotes is never a command; `$(…)`, backticks and heredocs fed to a shell are."""
    segments, nested, words, word, heredocs = [], [], [], None, []
    i, n, quote = 0, len(text), None

    def end_word():
        nonlocal word
        if word is not None:
            words.append(word)
            word = None

    def end_segment():
        end_word()
        if words:
            segments.append(list(words))
            words.clear()

    while i < n:
        c = text[i]
        if quote == "'":
            if c == "'":
                quote = None
            else:
                word += c
            i += 1
        elif c == "\\" and i + 1 < n:
            if text[i + 1] != "\n":
                word = (word or "") + text[i + 1]
            i += 2
        elif text.startswith("$(", i):
            depth, j = 1, i + 2
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
            nested.append(text[i + 2:j - 1])
            word = (word or "") + "$SUB"
            i = j
        elif c == "`":
            j = text.find("`", i + 1)
            if j < 0:
                raise ValueError("unterminated backtick")
            nested.append(text[i + 1:j])
            word = (word or "") + "$SUB"
            i = j + 1
        elif quote == '"':
            if c == '"':
                quote = None
            else:
                word += c
            i += 1
        elif c in "'\"":
            quote, word = c, word or ""
            i += 1
        elif c == "#" and word is None:
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("<<", i) and not text.startswith("<<<", i):
            m = re.compile(r"<<-?[ \t]*(['\"]?)([\w.-]+)\1").match(text, i)
            if m:
                end_word()
                heredocs.append(m.group(2))
                i = m.end()
            else:
                i += 2
        elif c == "\n" and heredocs:
            names = {os.path.basename(w) for w in words + ([word] if word else [])}
            to_shell = bool(names & SHELLS) and "ssh" not in names
            i += 1
            for delimiter in heredocs:
                body = []
                while i < n:
                    j = text.find("\n", i)
                    j = n if j < 0 else j
                    line, i = text[i:j], j + 1
                    if line.strip() == delimiter:
                        break
                    body.append(line)
                if to_shell:
                    nested.append("\n".join(body))
            heredocs = []
            end_segment()
        elif c in ";&|()\n":
            end_segment()
            i += 1
        elif c in " \t\r<>":
            end_word()
            i += 1
        else:
            word = (word or "") + c
            i += 1
    if quote:
        raise ValueError("unterminated quote")
    end_segment()
    return segments, nested


def check_option_value(value, depth):
    if re.match(r"(?i)\s*user[\s=]", value):
        return  # a login name, never a destination (`claude` is also the name of CT 103)
    if any(protected(part) for part in re.split(r"[\s=,\[\]]+", value) if part):
        raise Denied("an ssh option points at pve, ASUS or CT 103")
    key, _, rest = value.partition("=")
    if key.lower() in ("proxycommand", "localcommand"):
        check(rest, depth + 1)


def check_ssh(args, through_xargs, depth):
    options, destination, i = [], None, 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("-") and len(arg) > 1:
            options.append(arg)
            for pos, letter in enumerate(arg[1:], 1):
                if letter in SSH_VALUE_OPTS:
                    value = arg[pos + 1:]
                    if not value and i + 1 < len(args):
                        i += 1
                        value = args[i]
                    if letter == "F":
                        raise Denied("ssh -F can point an alias anywhere")
                    if letter != "l":  # -l is a login name
                        check_option_value(value, depth)
                    break
        elif destination is None:
            destination = arg
        else:
            break  # the remote command starts here
        i += 1
    if destination is None:
        if through_xargs:
            raise Denied("ssh destination comes from xargs and cannot be checked")
        return
    if "$" in destination or "{" in destination:
        raise Denied("ssh destination is a variable and cannot be checked")
    if protected(destination):
        raise Denied("ssh to %s" % host_of(destination))
    if host_of(destination) == "pve-op" and (options or destination != "pve-op"):
        raise Denied("pve-op only in the plain form `ssh pve-op <op>`")


def check_copy(program, args, depth):
    i = 0
    while i < len(args):
        arg = args[i]
        following = args[i + 1] if i + 1 < len(args) else ""
        if program == "rsync" and (arg in ("-e", "--rsh") or arg.startswith("--rsh=")):
            check(arg[6:] if arg.startswith("--rsh=") else following, depth + 1)
            i += 1 if arg.startswith("--rsh=") else 2
            continue
        if program in ("scp", "sftp") and arg.startswith(("-o", "-J", "-F")):
            if arg.startswith("-F"):
                raise Denied("%s -F can point an alias anywhere" % program)
            check_option_value(arg[2:] or following, depth)
            i += 1 if arg[2:] else 2
            continue
        if not arg.startswith("-"):
            remote = re.match(r"^[^/]*?(?=:)|^[^/]*@[^/]+", arg)
            target = arg if program in ("sftp", "ssh-copy-id", "mosh", "autossh") else (
                remote.group(0) if remote else None)
            if target is not None:
                if "$" in target.split(":")[0]:
                    raise Denied("%s destination is a variable and cannot be checked" % program)
                if protected(target) or host_of(target) == "pve-op":
                    raise Denied("%s to %s" % (program, host_of(target)))
        i += 1


def python_script(args):
    """The script a `python3 …` call runs, or "" (code from -c, a module or stdin)."""
    i = 0
    while i < len(args):
        if args[i] in ("-c", "-m", "-"):
            return ""
        if not args[i].startswith("-"):
            return args[i]
        i += 2 if args[i] in ("-W", "-X") else 1
    return ""


def check_git(args, depth):
    """core.sshCommand, given as `-c key=value` or `git config key value`, is a command."""
    for j, arg in enumerate(args):
        match = re.search(r"(?is)(?:^|=)core\.sshcommand=(.*)", arg)
        if match:
            check(match.group(1), depth + 1)
        elif arg.lower() == "core.sshcommand" and j + 1 < len(args):
            check(args[j + 1], depth + 1)


def check_segment(words, depth):
    i, skip_value = 0, False
    while i < len(words):
        w = words[i]
        if skip_value:
            skip_value = False
        elif i and w in ("-u", "-g", "-I"):
            skip_value = True
        elif not (re.match(r"^[A-Za-z_]\w*=", w) or os.path.basename(w) in PREFIXES
                  or (i and (w.startswith("-") or w == "{}" or re.match(r"^\d+[smhd]?$", w)))):
            break
        i += 1
    # an assignment before the program, or an argument of export/declare
    exports = i < len(words) and words[i] in ("export", "declare", "typeset", "readonly")
    for w in words if exports else words[:i]:
        if w.startswith("GIT_SSH_COMMAND="):
            check(w.split("=", 1)[1], depth + 1)
    if "-exec" in words:
        check_segment(words[words.index("-exec") + 1:], depth)
    if i >= len(words):
        return
    program, args = os.path.basename(words[i]).lower(), words[i + 1:]
    through_xargs = "xargs" in words[:i]
    script = python_script(args) if re.fullmatch(r"python[\d.]*", program) else ""
    if program in HANDOFF or os.path.basename(script) in HANDOFF:
        raise Denied("handoff starts a session in CT 103")
    if program == "ssh":
        check_ssh(args, through_xargs, depth)
    elif program == "git":
        check_git(args, depth)
    elif program in SSH_FAMILY:
        check_copy(program, args, depth)
    elif program in SHELLS:
        for j, arg in enumerate(args[:-1]):
            if re.match(r"^-[a-z]*c$", arg):
                check(args[j + 1], depth + 1)
                break
    elif program == "eval":
        check(" ".join(args), depth + 1)
    elif words[i].startswith("$") and any(host_of(a) in ("pve-ask", "asus-ask") for a in args):
        raise Denied("a variable command with a lane 3 host")


def check(text, depth=0):
    """Raise Denied when the shell text reaches pve or ASUS around pve-op, CT 103 or handoff."""
    if depth > 5:
        raise Denied("command nested too deeply to check")
    try:
        segments, nested = scan(text)
    except (ValueError, TypeError):
        if re.search(r"\b(ssh|scp|sftp|rsync)\b", text):
            raise Denied("cannot parse a command that uses ssh")
        return
    for words in segments:
        for name, why in KEY_NAMES.items():
            if any(name in w.lower() for w in words):
                raise Denied(why)
        check_segment(words, depth)
    for inner in nested:
        check(inner, depth + 1)


def main():
    try:
        command = json.load(sys.stdin)["tool_input"]["command"]
        if isinstance(command, list):
            command = shlex.join(command)
        check(command)
        return 0
    except Denied as e:
        reason = str(e)
    except Exception as e:  # fail closed: a crash would let the command run
        reason = "the guard could not read the command (%s)" % type(e).__name__
    print("ssh-straznik (HOM-714): denied, %s. Codex reaches pve and ASUS only with "
          "`ssh pve-op <op>` (`ssh pve-op help`) and neither logs in to CT 103 nor starts a "
          "handoff. Do not rephrase the command; tell the owner."
          % reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
