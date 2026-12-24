extends Node
## Moves what it is under up and down, as if it floats.

@export var far := 10.0
@export var seconds := 1.5

var _time := 0.0
var _was := 0.0


func _process(delta: float) -> void:
	_time += delta
	var now := sin(_time * TAU / seconds) * far
	if get_parent() is Node3D:
		get_parent().position.y += (now - _was) * 0.02
	else:
		get_parent().position.y += now - _was
	_was = now
