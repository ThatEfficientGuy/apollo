extends Label
## A bubble with words, above what it is under, while the player is near.

@export var near := 130.0


func _ready() -> void:
	hide()


func _process(_delta: float) -> void:
	var player := get_tree().get_first_node_in_group("player") as Node2D
	var me := get_parent() as Node2D
	visible = player != null and (player == me or player.global_position.distance_to(me.global_position) < near)
	position = Vector2(-size.x / 2, -90)
