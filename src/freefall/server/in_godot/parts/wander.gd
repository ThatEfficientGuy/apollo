extends Node
## What it is under walks around as it likes.

@export var speed := 80.0
@export var area := Vector2(1152, 648)

var _way := Vector2.ZERO
var _time := 0.0


func _ready() -> void:
	if get_parent().has_method("_ground_ahead") or "sees" in get_parent():
		get_parent().set_physics_process.call_deferred(false)  # no more following


func _physics_process(delta: float) -> void:
	_time -= delta
	var body := get_parent() as Node2D
	if _time <= 0:
		_time = randf_range(0.8, 2.5)
		_way = Vector2.from_angle(randf() * TAU)
	if not Rect2(Vector2.ZERO, area).grow(-40).has_point(body.position):
		_way = (area / 2 - body.position).normalized()
	if body is CharacterBody2D:
		body.move_and_collide(_way * speed * delta)
	else:
		body.position += _way * speed * delta
