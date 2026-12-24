extends Node
## What it is under runs away from the player.

@export var speed := 150.0
@export var sees := 250.0
@export var area := Vector2(1152, 648)


func _ready() -> void:
	if "sees" in get_parent():
		get_parent().set_physics_process.call_deferred(false)


func _physics_process(delta: float) -> void:
	var player := get_tree().get_first_node_in_group("player") as Node2D
	var body := get_parent() as Node2D
	if player == null or player.global_position.distance_to(body.global_position) > sees:
		return
	body.position += (body.global_position - player.global_position).normalized() * speed * delta
	body.position = body.position.clamp(Vector2(30, 30), area - Vector2(30, 30))
