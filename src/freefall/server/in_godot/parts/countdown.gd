extends Label
## Counts down, then starts again.

@export var seconds := 60.0


func _process(delta: float) -> void:
	seconds -= delta
	text = "%d" % maxi(ceili(seconds), 0)
	if seconds <= 0:
		set_process(false)
		get_tree().reload_current_scene.call_deferred()
