extends StaticBody2D
## Opens for a player with a key.

@export var needs_key := true


func _ready() -> void:
	$Touch.body_entered.connect(_on_touch)


func _on_touch(body: Node) -> void:
	if not body.is_in_group("player"):
		return
	var keys := int(body.get_meta("keys", 0))
	if needs_key and keys < 1:
		return
	body.set_meta("keys", maxi(keys - 1, 0))
	queue_free()
