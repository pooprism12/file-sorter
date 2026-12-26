#!/bin/zsh
# Tests, builds and packages build/mew.app
#   --skip-tests   leaves the tests out      --install   moves it to /Applications
set -euo pipefail
cd "${0:A:h}"
[[ " $* " == *" --skip-tests "* ]] || swift test
swift build -c release
app="build/mew.app"
rm -rf "$app"; mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp "$(swift build -c release --show-bin-path)/FileSorter" "$app/Contents/MacOS/"
cp Assets/AppIcon.icns Assets/folder.png Assets/folder-small.png Assets/mascot-pixel.png Assets/Monocraft-* "$app/Contents/Resources/"
cp Assets/Info.plist "$app/Contents/"
codesign --force --sign - "$app"
echo "Built $PWD/$app"
if [[ " $* " == *" --install "* ]]; then
  if pgrep -f "/Applications/mew.app/" > /dev/null; then echo "Quit mew first, then run this again."; exit 1; fi
  rm -rf /Applications/mew.app; mv "$app" /Applications/mew.app; rmdir build 2>/dev/null || true; echo "Installed /Applications/mew.app"
fi
