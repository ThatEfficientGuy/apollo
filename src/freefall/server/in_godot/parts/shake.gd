extends Node
## Under the player: the picture shakes when a life is lost.

@export var strength := 12.0
@export var seconds := 0.35

var _lives := -1
var _left := 0.0


func _process(delta: float) -> void:
	var count := 0
	for l in get_tree().get_nodes_in_group("health"):
		if "lives" in l:
			count += l.lives
	if _lives >= 0 and count < _lives:
		_left = seconds
	_lives = count
	var camera := get_viewport().get_camera_2d()
	if camera == null or _left <= 0:
		return
	_left -= delta
	camera.offset = Vector2(randf_range(-1, 1), randf_range(-1, 1)) * strength if _left > 0 else Vector2.ZERO
