extends Node
## Turns what it is under, all the time.

@export var turns := 0.5  # in one second


func _process(delta: float) -> void:
	if get_parent() is Node3D:
		get_parent().rotate_y(TAU * turns * delta)
	else:
		get_parent().rotation += TAU * turns * delta
