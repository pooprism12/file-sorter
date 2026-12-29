"""Check which operating system computer runs on"""

import platform

NAMES = {
    "Darwin": "macOS",  
    "Windows": "Windows",
    "Linux": "Linux",
}

# return: macOS, Windows, Linux, or unknown
def get_system():
    return NAMES.get(platform.system(), "Unknown")


if __name__ == "__main__":
    print(get_system())
