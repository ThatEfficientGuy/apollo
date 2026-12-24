extends Node
## Put it under the player: Shift gives a short, fast dash.

@export var key: Key = KEY_SHIFT
@export var speed := 900.0
@export var seconds := 0.15
@export var pause := 0.5  # before the next dash

var _left := 0.0
var _rest := 0.0
var _way := Vector2.RIGHT
@onready var _body := get_parent() as CharacterBody2D


func _physics_process(delta: float) -> void:
	_rest -= delta
	if _body.velocity.length() > 10:
		_way = Vector2(_body.velocity.x, 0).normalized() if absf(_body.velocity.x) > 1 else _body.velocity.normalized()
	if Input.is_physical_key_pressed(key) and _rest <= 0:
		_rest = pause
		_left = seconds
	if _left > 0:
		_left -= delta
		_body.move_and_collide(_way * speed * delta)
