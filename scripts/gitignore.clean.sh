## GITIGNORE CLEAN
###############################################################################
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
git_unexclude ".sessions/*" ".agentsignore" ".skillsignore"
###############################################################################
