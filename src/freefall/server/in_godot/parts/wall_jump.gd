extends Node
## Under a player that jumps: it can also jump off a wall.

@export var force := 560.0

@onready var _body := get_parent() as CharacterBody2D


func _physics_process(_delta: float) -> void:
	if _body == null or not _body.is_on_wall_only():
		return
	if _body.velocity.y > 90:
		_body.velocity.y = 90  # it slides down slowly
	if Input.is_action_just_pressed("ui_accept") or Input.is_action_just_pressed("ui_up"):
		_body.velocity.y = -force
