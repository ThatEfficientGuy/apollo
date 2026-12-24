extends Area2D
## Who fell or was hurt comes back here, once it was touched.

var _on := false


func _ready() -> void:
	modulate = Color(0.6, 0.6, 0.6)
	body_entered.connect(_touched)


func _touched(body: Node) -> void:
	if _on or not body.is_in_group("player"):
		return
	_on = true
	modulate = Color.WHITE
	if "_start" in body:
		body._start = body.position
	for n in get_tree().root.find_children("*", "Node", true, false):
		if "_starts" in n and body in n._starts:
			n._starts[body] = body.global_position
