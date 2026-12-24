extends Node
## Put it under the player: coins that are near fly to it.

@export var far := 200.0
@export var speed := 500.0


func _process(delta: float) -> void:
	var at: Vector2 = get_parent().global_position
	for coin in get_tree().get_nodes_in_group("coin"):
		if coin.global_position.distance_to(at) < far:
			coin.global_position = coin.global_position.move_toward(at, speed * delta)
