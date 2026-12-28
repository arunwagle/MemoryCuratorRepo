package acquisition

// Only the release build can supply an embedded reviewed distribution policy.
// Never infer trust from the kit, CLI flags, a working tree or environment.
var packaged policy

func Distribution() (Controller, bool) {
	return Controller{p: packaged}, len(packaged.root) > 0 && packaged.release > 0 && packaged.compat.ApplicationSchema == "0001_probe" && packaged.compat.TemporalSchema == "1.19" && packaged.compat.VisibilitySchema == "1.15"
}
