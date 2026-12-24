extends Node2D
## When what it is under goes away, it bursts into pieces.

@export var color := Color("ff922b")
@export var pieces := 24


func _ready() -> void:
	get_parent().tree_exiting.connect(_burst)


func _burst() -> void:
	var me := get_parent() as Node2D
	if me == null or not me.is_queued_for_deletion() or not me.is_inside_tree():
		return  # the whole scene ends, not only this
	var scene := me.get_tree().current_scene
	if scene == null or scene.is_queued_for_deletion():
		return
	var bits := CPUParticles2D.new()
	bits.position = me.global_position
	bits.amount = pieces
	bits.one_shot = true
	bits.explosiveness = 1.0
	bits.lifetime = 0.7
	bits.spread = 180
	bits.gravity = Vector2(0, 500)
	bits.initial_velocity_min = 120
	bits.initial_velocity_max = 320
	bits.scale_amount_min = 4
	bits.scale_amount_max = 10
	bits.color = color
	bits.finished.connect(bits.queue_free)
	scene.add_child.call_deferred(bits)
	bits.set_deferred("emitting", true)
