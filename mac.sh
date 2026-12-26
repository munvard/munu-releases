#!/bin/bash
mkdir -p out; fail=0; R=out/result.txt
say(){ if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; fail=$((fail+1)); fi | tee -a $R; }
shot(){ screencapture -x "out/$1.png" 2>>$R; }
echo "macOS $(sw_vers -productVersion) $(uname -m) cores $(sysctl -n hw.ncpu)" | tee $R
V=$(cat version.txt); F=Munu-$V-macos-arm64.dmg; APP=/Applications/Munu.app; BIN=$APP/Contents/MacOS/Munu
curl -sfL -o $F https://github.com/munvard/munu-releases/releases/download/$([ -f tag.txt ] && cat tag.txt || echo v$V)/$F; say $? "download $F"
# the mark a browser puts on a download, so that Gatekeeper judges it as it does for a person
xattr -w com.apple.quarantine "0081;00000000;Safari;" $F
hdiutil attach -nobrowse -mountpoint /tmp/munu $F >/dev/null; say $? "the disk image opens"; ls /tmp/munu | tee -a $R
cp -R /tmp/munu/Munu.app /Applications/; say $? "copied to Applications"; hdiutil detach /tmp/munu >/dev/null
spctl -a -vv $APP 2>&1 | tee -a $R; spctl -a $APP; say $? "Gatekeeper lets it start"
xcrun stapler validate $APP >/dev/null 2>&1; say $? "the notarization ticket is inside"
$BIN --version | tee -a $R; say ${PIPESTATUS[0]} "--version"
$BIN --selftest 2>out/selftest.err.txt | tee -a $R; say ${PIPESTATUS[0]} "--selftest"
xattr -dr com.apple.quarantine $APP
export MUNU_HOME="$RUNNER_TEMP/Մունու é 用户/munu"; mkdir -p "$(dirname "$MUNU_HOME")"
$BIN >out/app.out.txt 2>&1 & P=$!
for s in 4 8 18 30 40; do sleep $s; shot fresh-$SECONDS; done
kill -0 $P 2>/dev/null; say $? "alive after 100 s"
top -l 3 -s 5 -pid $P -stats pid,cpu,mem | tail -1 | tee -a $R
$BIN >out/second.txt 2>&1 & Q=$!; sleep 12; [ "$(pgrep -x Munu | wc -l)" -le 1 ]; say $? "started a second time: $(pgrep -x Munu | wc -l) running"
shot second
kill $P; sleep 6; kill -0 $P 2>/dev/null; [ $? -ne 0 ]; say $? "quits when asked"
find "$RUNNER_TEMP" -path '*munu*' -name '*.log' -exec cp {} out/ \; 2>/dev/null
ls ~/Library/Logs/DiagnosticReports 2>/dev/null | grep -i munu | tee -a $R; cp ~/Library/Logs/DiagnosticReports/*unu* out/ 2>/dev/null
cat $R; grep -c '^FAIL' $R; ! grep -q '^FAIL' $R
