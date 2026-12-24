extends Node
## What it is under runs after the player. Touching costs a life.

@export var speed := 130.0
@export var sees := 2000.0  # how far, in pixels

var _rest := 0.0


func _ready() -> void:
	if get_parent().has_method("_ground_ahead") or "sees" in get_parent():
		get_parent().set_physics_process.call_deferred(false)  # its own way of walking stops


func _physics_process(delta: float) -> void:
	_rest -= delta
	var player := get_tree().get_first_node_in_group("player") as Node2D
	var body := get_parent() as Node2D
	if player == null:
		return
	var way := player.global_position - body.global_position
	if way.length() > sees:
		return
	if way.length() < 46:
		if _rest <= 0:
			_rest = 1.0
			_hurt()
		return
	var step := way.normalized() * speed * delta
	if body is CharacterBody2D:
		body.move_and_collide(step)
	else:
		body.position += step


func _hurt() -> void:
	if get_tree().has_group("health"):
		get_tree().call_group("health", "lose", 1)
	else:
		get_tree().reload_current_scene.call_deferred()
