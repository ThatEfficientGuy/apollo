extends CharacterBody2D
## Runs after the player and hurts it.

@export var speed := 130.0
@export var sees := 2000.0  # how far, in pixels

var _rest := 0.0


func _physics_process(delta: float) -> void:
	_rest -= delta
	var player := get_tree().get_first_node_in_group("player") as Node2D
	if player == null:
		return
	var way := player.global_position - global_position
	velocity = way.normalized() * speed if way.length() < sees else Vector2.ZERO
	move_and_slide()
	for i in get_slide_collision_count():
		if get_slide_collision(i).get_collider() == player and _rest <= 0:
			_rest = 1.0
			_hurt()


func _hurt() -> void:
	if get_tree().has_group("health"):
		get_tree().call_group("health", "lose", 1)
	else:
		get_tree().reload_current_scene.call_deferred()
