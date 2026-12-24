extends Node2D
## A night sky with stars that move down slowly.

@export var many := 150
@export var speed := 40.0

var _stars: Array[Vector3] = []  # where, and how near


func _ready() -> void:
	var view := get_viewport_rect().size
	for i in many:
		_stars.append(Vector3(randf() * view.x, randf() * view.y, randf_range(0.3, 1.0)))


func _process(delta: float) -> void:
	var view := get_viewport_rect().size
	for i in _stars.size():
		_stars[i].y = fmod(_stars[i].y + speed * _stars[i].z * delta, view.y)
	queue_redraw()


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, get_viewport_rect().size), Color("0b1026"))
	for s in _stars:
		draw_circle(Vector2(s.x, s.y), s.z * 2.0, Color(1, 1, 1, s.z))
