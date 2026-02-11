"""Terminal formatting utilities."""


class C:
    BOLD = "\033[1m"
    DIM = "\033[2m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    MAGENTA = "\033[35m"
    RESET = "\033[0m"


def log(icon, msg, color=C.RESET):
    print(f"{color}{icon} {msg}{C.RESET}", flush=True)


def banner(title):
    rule = "\u2500" * 60
    print(f"\n{C.BOLD}{C.CYAN}{rule}\n  {title}\n{rule}{C.RESET}\n", flush=True)
