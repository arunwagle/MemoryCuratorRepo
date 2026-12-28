package installation

import (
	"os"
	"os/exec"
	"strconv"
)

// handoff starts only an internal coordinator, never normal media dispatch.
// C14 supplies the pinned interpreter. The parent relinquishes its descriptor
// only after Start has duplicated it. Neither side calls LOCK_UN.
func (s *Session) handoff(root *os.Root, cmd *exec.Cmd) error {
	if s.lock == nil || s.journal.Phase != "staged" || len(cmd.ExtraFiles) != 0 {
		return ErrHold
	}
	state, e := child(root, "state", false, true)
	if e != nil {
		return e
	}
	defer state.Close()
	current, e := load(state)
	if e != nil || current != s.journal {
		return ErrHold
	}
	fd, e := state.Open(".")
	if e != nil {
		return ErrStorage
	}
	defer fd.Close()
	cmd.ExtraFiles = []*os.File{s.lock, fd}
	cmd.Args = append(cmd.Args, s.journal.ID, strconv.FormatInt(s.journal.Revision, 10))
	if cmd.Start() != nil {
		return ErrHold
	}
	return s.Close()
}
