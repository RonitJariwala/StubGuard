mkdir -p src/components src/pages src/lib src/hooks src/test src/theme public
place() {
  base="${1%.*}"; ext="${1##*.}"
  newest=$(ls -t ~/Downloads/"$base.$ext" ~/Downloads/"$base ("*").$ext" 2>/dev/null | head -1)
  if [ -n "$newest" ]; then cp "$newest" "$2/$1" && echo "placed  $2/$1"; else echo "MISSING $1"; fi
}
for f in App.tsx main.tsx styles.css types.ts; do place $f src; done
place ThemeContext.tsx src/theme
for f in CommandPalette CrossChecks DocumentViewer Drawer Dropzone Evidence GlobalDrop Header Icons \
         QueueTable QueueTable.test ReportPanel ReportPanel.test SampleList ScoreMeter ShortcutsDialog Workspace; do
  place $f.tsx src/components; done
for f in Batch HowItWorks Review; do place $f.tsx src/pages; done
for f in api.ts css.ts explain.ts explain.test.ts format.ts format.test.ts keys.ts marks.ts marks.test.ts toast.tsx; do
  place $f src/lib; done
place useBatchQueue.ts src/hooks
place useBatchQueue.test.ts src/hooks
place setup.ts src/test
place fixtures.ts src/test
place theme-boot.js public
