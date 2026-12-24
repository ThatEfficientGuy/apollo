extends Node2D
## Leaves dots behind that fade.

@export var color := Color(1, 1, 1, 0.8)
@export var size := 7.0
@export var seconds := 0.8

var _dots: Array[Vector3] = []  # where, and how old


func _ready() -> void:
	top_level = true  # the dots stay where they are
	global_position = Vector2.ZERO
	z_index = -1


func _process(delta: float) -> void:
	var at: Vector2 = get_parent().global_position
	if _dots.is_empty() or Vector2(_dots[-1].x, _dots[-1].y).distance_to(at) > 14:
		_dots.append(Vector3(at.x, at.y, 0))
	for i in _dots.size():
		_dots[i].z += delta
	_dots = _dots.filter(func(d): return d.z < seconds)
	queue_redraw()


func _draw() -> void:
	for d in _dots:
		var left := 1.0 - d.z / seconds
		draw_circle(Vector2(d.x, d.y), size * left, Color(color, color.a * left))
