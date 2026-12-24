extends CharacterBody3D
## Runs after the player and hurts it.

@export var speed := 3.0

var _rest := 0.0


func _physics_process(delta: float) -> void:
	_rest -= delta
	if not is_on_floor():
		velocity += get_gravity() * delta
	var player := get_tree().get_first_node_in_group("player") as Node3D
	if player == null:
		return
	var way := player.global_position - global_position
	way.y = 0
	velocity.x = way.normalized().x * speed
	velocity.z = way.normalized().z * speed
	move_and_slide()
	if global_position.distance_to(player.global_position) < 1.3 and _rest <= 0:
		_rest = 1.0
		if get_tree().has_group("health"):
			get_tree().call_group("health", "lose", 1)
		else:
			get_tree().reload_current_scene.call_deferred()
