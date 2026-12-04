## TASKMASTER CLEAN
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
echo "Cleaning taskmaster defaults..."
TASKMASTER_DIR="$LOCAL/.taskmaster"
# invariant: only files still identical to the copied defaults are removed; edited files hold user data
for name in config.json state.json; do
  if cmp -s "$TASKMASTER_DIR/$name" "$SOURCE/taskmaster/$name"; then
    rm "$TASKMASTER_DIR/$name"
  fi
done
if diff -rq "$TASKMASTER_DIR/reports" "$SOURCE/taskmaster/reports" > /dev/null 2>&1; then
  rm -r "$TASKMASTER_DIR/reports"
fi
[ -s "$TASKMASTER_DIR/tasks/tasks.json" ] || rm -f "$TASKMASTER_DIR/tasks/tasks.json"
rmdir "$TASKMASTER_DIR/tasks" "$TASKMASTER_DIR" 2> /dev/null
git_unexclude ".taskmaster/state.json"
echo "Taskmaster defaults cleaned."
