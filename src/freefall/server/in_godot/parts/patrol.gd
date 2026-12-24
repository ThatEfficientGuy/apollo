extends Node
## What it is under goes to and fro.

@export var speed := 90.0
@export var far := 150.0  # to each side of where it starts

var _start := 0.0
var _way := 1.0


func _ready() -> void:
	_start = (get_parent() as Node2D).position.x
	if get_parent().has_method("_ground_ahead") or "sees" in get_parent():
		get_parent().set_physics_process.call_deferred(false)


func _physics_process(delta: float) -> void:
	var body := get_parent() as Node2D
	var step := Vector2(_way * speed * delta, 0)
	var stopped := false
	if body is CharacterBody2D:
		var hit: KinematicCollision2D = body.move_and_collide(step)
		stopped = hit != null
	else:
		body.position += step
	if stopped or (body.position.x - _start) * _way > far:
		_way = -_way
