import logging
from app.api.dispatcher import dispatcher
from app.engine.game.hero_action import free_interaction_in_range, hero_action_step, resolve_hero_action
from app.engine.manager import GameInstance
from app.schemas import messages as msg

logger = logging.getLogger(__name__)


@dispatcher.register(msg.Move)
def handle_move(game: GameInstance, player_id: str, message: msg.Move):
    player = game.players.get(player_id)
    if player is None or player.is_downed or not player.is_alive:
        return
    dx, dy = message.direction.delta
    game.step_player_move(player_id, dx, dy)


@dispatcher.register(msg.MoveIntent)
def handle_move_intent(game: GameInstance, player_id: str, message: msg.MoveIntent):
    # Held keyboard direction. The update tick paces the actual stepping
    # (see GameInstance.update_tick), so movement speed is server-authoritative.
    game.set_move_intent(player_id, message.dx, message.dy)


@dispatcher.register(msg.MoveStep)
def handle_move_step(game: GameInstance, player_id: str, message: msg.MoveStep):
    game.queue_move_step(player_id, message.seq, message.dx, message.dy, replaces=message.replaces)


@dispatcher.register(msg.MoveStop)
def handle_move_stop(game: GameInstance, player_id: str, message: msg.MoveStop):
    game.stop_move(player_id, message.last_seq)


@dispatcher.register(msg.Resume)
def handle_resume(game: GameInstance, player_id: str, message: msg.Resume):
    if player_id in game.players:
        player = game.players[player_id]
        if player.movement.has_hero_action():
            player.last_auto_move_time = 0.0
            player.reset_move_cooldown()


@dispatcher.register(msg.PickupFloor)
def handle_pickup_floor(game: GameInstance, player_id: str, message: msg.PickupFloor):
    game.pickup_floor_items(player_id)


@dispatcher.register(msg.TapCell)
def handle_tap_cell(game: GameInstance, player_id: str, message: msg.TapCell):
    player = game.players.get(player_id)
    if player is None or player.is_downed or not player.is_alive:
        return
    action = resolve_hero_action(game, player, message.x, message.y)
    if action is None:
        return
    player.movement.set_hero_action(action)
    if free_interaction_in_range(game, player, action):
        hero_action_step(game, player)


@dispatcher.register(msg.ExecuteItemAction)
def handle_execute_item_action(
    game: GameInstance, player_id: str, message: msg.ExecuteItemAction
):
    # Generic SPD-style dispatch: {item_id, action, target_x?, target_y?}.
    game.execute_item_action(
        player_id,
        message.item_id,
        message.action,
        message.target_x,
        message.target_y,
    )


@dispatcher.register(msg.SetQuickslot)
def handle_set_quickslot(game: GameInstance, player_id: str, message: msg.SetQuickslot):
    game.set_quickslot(player_id, message.index, message.item_id)


@dispatcher.register(msg.UseQuickslot)
def handle_use_quickslot(game: GameInstance, player_id: str, message: msg.UseQuickslot):
    game.use_quickslot(
        player_id,
        message.index,
        message.target_x,
        message.target_y,
    )


# --- legacy handlers (thin wrappers over the generic dispatch) ---


@dispatcher.register(msg.EquipItem)
def handle_equip_item(game: GameInstance, player_id: str, message: msg.EquipItem):
    game.equip_item_in_slot(player_id, message.item_id, message.slot)


@dispatcher.register(msg.DropItem)
def handle_drop_item(game: GameInstance, player_id: str, message: msg.DropItem):
    game.execute_item_action(player_id, message.item_id, "DROP")


@dispatcher.register(msg.UseItem)
def handle_use_item(game: GameInstance, player_id: str, message: msg.UseItem):
    game.use_item(player_id, message.item_id)


@dispatcher.register(msg.SelectScrollTarget)
def handle_select_scroll_target(
    game: GameInstance, player_id: str, message: msg.SelectScrollTarget
):
    game.select_scroll_target(player_id, message.scroll_id, message.item_id)


@dispatcher.register(msg.ChooseImbueWand)
def handle_choose_imbue_wand(
    game: GameInstance, player_id: str, message: msg.ChooseImbueWand
):
    game.imbue_wand(player_id, message.staff_id, message.wand_id)


@dispatcher.register(msg.ChooseSealArmor)
def handle_choose_seal_armor(
    game: GameInstance, player_id: str, message: msg.ChooseSealArmor
):
    game.choose_seal_armor(player_id, message.seal_id, message.armor_id)


@dispatcher.register(msg.AnswerSealPrompt)
def handle_answer_seal_prompt(
    game: GameInstance, player_id: str, message: msg.AnswerSealPrompt
):
    game.answer_seal_prompt(player_id, message.index)


@dispatcher.register(msg.EquipGhostItem)
def handle_equip_ghost_item(
    game: GameInstance, player_id: str, message: msg.EquipGhostItem
):
    game.equip_ghost_item(
        player_id,
        message.rose_id,
        message.slot,
        message.item_id,
    )


@dispatcher.register(msg.ChangeDifficulty)
def handle_change_difficulty(
    game: GameInstance, player_id: str, message: msg.ChangeDifficulty
):
    game.request_difficulty_change(message.difficulty)


@dispatcher.register(msg.Attack)
def handle_attack(game: GameInstance, player_id: str, message: msg.Attack):
    game.attack_mob(player_id, message.target_id)


@dispatcher.register(msg.ConfirmChasmFall)
def handle_confirm_chasm_fall(
    game: GameInstance, player_id: str, message: msg.ConfirmChasmFall
):
    game.confirm_chasm_fall(player_id, message.x, message.y)


@dispatcher.register(msg.AlchemyPreview)
def handle_alchemy_preview(
    game: GameInstance, player_id: str, message: msg.AlchemyPreview
):
    game.alchemy_preview(player_id, message.ingredient_ids)


@dispatcher.register(msg.AlchemyBrew)
def handle_alchemy_brew(game: GameInstance, player_id: str, message: msg.AlchemyBrew):
    game.alchemy_brew(player_id, message.ingredient_ids, message.recipe_index)


@dispatcher.register(msg.AlchemyEnergize)
def handle_alchemy_energize(
    game: GameInstance, player_id: str, message: msg.AlchemyEnergize
):
    game.alchemy_energize(player_id, message.item_id, message.all_items)


@dispatcher.register(msg.AlchemyTrinketChoose)
def handle_alchemy_trinket_choose(
    game: GameInstance, player_id: str, message: msg.AlchemyTrinketChoose
):
    game.alchemy_trinket_choose(player_id, message.catalyst_id, message.kind)


@dispatcher.register(msg.ToolkitEnergize)
def handle_toolkit_energize(
    game: GameInstance, player_id: str, message: msg.ToolkitEnergize
):
    game.toolkit_energize(player_id, message.toolkit_id, message.levels)


@dispatcher.register(msg.AnkhChoice)
def handle_ankh_choice(game: GameInstance, player_id: str, message: msg.AnkhChoice):
    game.ankh_choice(player_id, message.kept_item_ids)


@dispatcher.register(msg.Resurrect)
def handle_resurrect(game: GameInstance, player_id: str, message: msg.Resurrect):
    game.resurrect_player(player_id)


@dispatcher.register(msg.RangedAttack)
def handle_ranged_attack(
    game: GameInstance, player_id: str, message: msg.RangedAttack
):
    game.perform_ranged_attack(
        player_id,
        message.item_id,
        message.target_x,
        message.target_y,
        message.target_entity_id,
    )


@dispatcher.register(msg.Search)
def handle_search(game: GameInstance, player_id: str, message: msg.Search):
    game.search(player_id)


@dispatcher.register(msg.Wait)
def handle_wait(game: GameInstance, player_id: str, message: msg.Wait):
    game.wait(player_id)


@dispatcher.register(msg.SendChat)
def handle_send_chat(game: GameInstance, player_id: str, message: msg.SendChat):
    game.handle_chat(player_id, message.channel, message.text)


@dispatcher.register(msg.ChooseSubclass)
def handle_choose_subclass(
    game: GameInstance, player_id: str, message: msg.ChooseSubclass
):
    game.choose_subclass(player_id, message.subclass)


@dispatcher.register(msg.UpgradeTalent)
def handle_upgrade_talent(
    game: GameInstance, player_id: str, message: msg.UpgradeTalent
):
    if not game.upgrade_talent(player_id, message.talent):
        logger.warning("Upgrade talent failed for %s: %s", player_id, message.talent)


@dispatcher.register(msg.ChooseArmorAbility)
def handle_choose_armor_ability(
    game: GameInstance, player_id: str, message: msg.ChooseArmorAbility
):
    game.choose_armor_ability(player_id, message.ability)


@dispatcher.register(msg.UseComboMove)
def handle_use_combo_move(
    game: GameInstance, player_id: str, message: msg.UseComboMove
):
    game.use_combo_move(player_id, message.move, message.target_x, message.target_y)


@dispatcher.register(msg.UseArmorAbility)
def handle_use_armor_ability(
    game: GameInstance, player_id: str, message: msg.UseArmorAbility
):
    game.use_armor_ability(
        player_id, message.ability, message.target_x, message.target_y, message.option
    )


@dispatcher.register(msg.TriggerBerserk)
def handle_trigger_berserk(
    game: GameInstance, player_id: str, message: msg.TriggerBerserk
):
    game.trigger_berserk(player_id)


@dispatcher.register(msg.TriggerMomentum)
def handle_trigger_momentum(
    game: GameInstance, player_id: str, message: msg.TriggerMomentum
):
    game.trigger_momentum(player_id)


@dispatcher.register(msg.TriggerSnipersMark)
def handle_trigger_snipers_mark(
    game: GameInstance, player_id: str, message: msg.TriggerSnipersMark
):
    game.trigger_snipers_mark(player_id)


@dispatcher.register(msg.PreparationStrike)
def handle_preparation_strike(
    game: GameInstance, player_id: str, message: msg.PreparationStrike
):
    game.preparation_strike(player_id, message.target_x, message.target_y)


@dispatcher.register(msg.DuelistFinisher)
def handle_duelist_finisher(
    game: GameInstance, player_id: str, message: msg.DuelistFinisher
):
    player = game.players.get(player_id)
    if player and not player.is_downed and player.is_alive:
        game.action_duelist_finisher(player, message.target_x, message.target_y)


@dispatcher.register(msg.UseWeaponAbility)
def handle_use_weapon_ability(
    game: GameInstance, player_id: str, message: msg.UseWeaponAbility
):
    game.use_weapon_ability(
        player_id,
        target_x=message.target_x,
        target_y=message.target_y,
        use_secondary=message.use_secondary,
        use_ring=message.use_ring,
    )


@dispatcher.register(msg.SwapWeapons)
def handle_swap_weapons(
    game: GameInstance, player_id: str, message: msg.SwapWeapons
):
    game.swap_weapons(player_id)


@dispatcher.register(msg.UseMonkAbility)
def handle_use_monk_ability(
    game: GameInstance, player_id: str, message: msg.UseMonkAbility
):
    game.use_monk_ability(
        player_id,
        ability_id=message.ability,
        target_x=message.target_x,
        target_y=message.target_y,
    )


@dispatcher.register(msg.CastClericSpell)
def handle_cast_cleric_spell(
    game: GameInstance, player_id: str, message: msg.CastClericSpell
):
    player = game.players.get(player_id)
    if player and not player.is_downed and player.is_alive:
        game.cast_spell(player, message.spell, message.target_x, message.target_y, message.item_id)


@dispatcher.register(msg.SetClericQuickSpell)
def handle_set_cleric_quick_spell(
    game: GameInstance, player_id: str, message: msg.SetClericQuickSpell
):
    player = game.players.get(player_id)
    if player and not player.is_downed and player.is_alive:
        game.set_cleric_quick_spell(player, message.spell)


@dispatcher.register(msg.MetamorphChoose)
def handle_metamorph_choose(
    game: GameInstance, player_id: str, message: msg.MetamorphChoose
):
    game.metamorph_choose(player_id, message.talent)


@dispatcher.register(msg.MetamorphReplace)
def handle_metamorph_replace(
    game: GameInstance, player_id: str, message: msg.MetamorphReplace
):
    game.metamorph_replace(player_id, message.old_talent, message.new_talent)


@dispatcher.register(msg.MetamorphCancel)
def handle_metamorph_cancel(
    game: GameInstance, player_id: str, message: msg.MetamorphCancel
):
    game.metamorph_cancel(player_id)


@dispatcher.register(msg.ChooseDivineInspirationTier)
def handle_choose_divine_inspiration_tier(
    game: GameInstance, player_id: str, message: msg.ChooseDivineInspirationTier
):
    game.choose_divine_inspiration_tier(player_id, message.tier)


@dispatcher.register(msg.CancelDivineInspiration)
def handle_cancel_divine_inspiration(
    game: GameInstance, player_id: str, message: msg.CancelDivineInspiration
):
    game.cancel_divine_inspiration(player_id)


@dispatcher.register(msg.AdminTeleport)
def handle_admin_teleport(
    game: GameInstance, player_id: str, message: msg.AdminTeleport
):
    game.admin_teleport(player_id, message.target_floor)


@dispatcher.register(msg.AdminLevelUp)
def handle_admin_level_up(
    game: GameInstance, player_id: str, message: msg.AdminLevelUp
):
    game.admin_level_up(player_id)


@dispatcher.register(msg.AdminGiveItem)
def handle_admin_give_item(
    game: GameInstance, player_id: str, message: msg.AdminGiveItem
):
    game.admin_give_item(
        player_id,
        message.item_kind,
        level=message.level,
        cursed=message.cursed,
        enchant=message.enchant,
    )


@dispatcher.register(msg.AdminSetHp)
def handle_admin_set_hp(
    game: GameInstance, player_id: str, message: msg.AdminSetHp
):
    game.admin_set_hp(player_id, hp=message.hp, hp_pct=message.hp_pct)


@dispatcher.register(msg.NpcInteract)
def handle_npc_interact(
    game: GameInstance, player_id: str, message: msg.NpcInteract
):
    game.npc_interact(player_id, message.npc_id)


@dispatcher.register(msg.AllyInteract)
def handle_ally_interact(
    game: GameInstance, player_id: str, message: msg.AllyInteract
):
    game.ally_interact(player_id, message.ally_id)


@dispatcher.register(msg.ShopBuy)
def handle_shop_buy(game: GameInstance, player_id: str, message: msg.ShopBuy):
    game.shop_buy(player_id, message.npc_id, message.item_id)


@dispatcher.register(msg.ShopSell)
def handle_shop_sell(game: GameInstance, player_id: str, message: msg.ShopSell):
    game.shop_sell(player_id, message.item_id)


@dispatcher.register(msg.ImpClaimReward)
def handle_imp_claim_reward(
    game: GameInstance, player_id: str, message: msg.ImpClaimReward
):
    game.imp_claim_reward(player_id, message.npc_id)


@dispatcher.register(msg.GhostClaimReward)
def handle_ghost_claim_reward(
    game: GameInstance, player_id: str, message: msg.GhostClaimReward
):
    game.ghost_claim_reward(player_id, message.npc_id, message.choice)


@dispatcher.register(msg.WandmakerClaimReward)
def handle_wandmaker_claim_reward(
    game: GameInstance, player_id: str, message: msg.WandmakerClaimReward
):
    game.wandmaker_claim_reward(player_id, message.npc_id, message.choice)


@dispatcher.register(msg.RatKingCrownChoice)
def handle_rat_king_crown_choice(
    game: GameInstance, player_id: str, message: msg.RatKingCrownChoice
):
    game.rat_king_crown_choice(player_id, message.npc_id, message.accept)


@dispatcher.register(msg.BlacksmithEnterMine)
def handle_blacksmith_enter_mine(
    game: GameInstance, player_id: str, message: msg.BlacksmithEnterMine
):
    game.blacksmith_enter_mine(player_id, npc_id=message.npc_id)


@dispatcher.register(msg.BlacksmithExitMine)
def handle_blacksmith_exit_mine(
    game: GameInstance, player_id: str, message: msg.BlacksmithExitMine
):
    game.blacksmith_exit_mine(player_id)


@dispatcher.register(msg.BlacksmithAction)
def handle_blacksmith_action(
    game: GameInstance, player_id: str, message: msg.BlacksmithAction
):
    game.blacksmith_action(
        player_id,
        message.npc_id,
        message.action,
        item_id=message.item_id,
        item_id_2=message.item_id_2,
        choice_index=message.choice_index,
    )


@dispatcher.register(msg.AmuletSceneChoice)
def handle_amulet_scene_choice(
    game: GameInstance, player_id: str, message: msg.AmuletSceneChoice
):
    game.amulet_scene_choice(player_id, message.exit)


@dispatcher.register(msg.ConfirmAscend)
def handle_confirm_ascend(game: GameInstance, player_id: str, message: msg.ConfirmAscend):
    game.confirm_ascend(player_id, message.accept)


@dispatcher.register(msg.SelectStoneTarget)
def handle_select_stone_target(
    game: GameInstance, player_id: str, message: msg.SelectStoneTarget
):
    game.select_stone_target(player_id, message.stone_id, message.item_id)


@dispatcher.register(msg.SelectDartSeed)
def handle_select_dart_seed(game: GameInstance, player_id: str, message: msg.SelectDartSeed):
    game.select_dart_seed(player_id, message.dart_id, message.seed_id)


@dispatcher.register(msg.TipDarts)
def handle_tip_darts(game: GameInstance, player_id: str, message: msg.TipDarts):
    game.tip_darts(player_id, message.dart_id, message.seed_id, message.all)


@dispatcher.register(msg.CleanDarts)
def handle_clean_darts(game: GameInstance, player_id: str, message: msg.CleanDarts):
    game.clean_darts(player_id, message.dart_id, message.all)


@dispatcher.register(msg.StoneIntuitionChooseItem)
def handle_stone_intuition_choose_item(
    game: GameInstance, player_id: str, message: msg.StoneIntuitionChooseItem
):
    game.stone_intuition_pick(player_id, message.stone_id, message.item_id)


@dispatcher.register(msg.StoneIntuitionGuess)
def handle_stone_intuition_guess(
    game: GameInstance, player_id: str, message: msg.StoneIntuitionGuess
):
    game.stone_intuition_guess(
        player_id, message.stone_id, message.item_id, message.guessed_kind
    )


@dispatcher.register(msg.StoneAugmentChoose)
def handle_stone_augment_choose(
    game: GameInstance, player_id: str, message: msg.StoneAugmentChoose
):
    game.stone_augment_choose(
        player_id, message.stone_id, message.item_id, message.augment_type
    )


@dispatcher.register(msg.ChooseEnchant)
def handle_choose_enchant(
    game: GameInstance, player_id: str, message: msg.ChooseEnchant
):
    game.choose_enchant(player_id, message.target_id, message.choice_index)


@dispatcher.register(msg.TenguJoinResponse)
def handle_tengu_join_response(
    game: GameInstance, player_id: str, message: msg.TenguJoinResponse
):
    game.respond_tengu_join(player_id, message.approve)


@dispatcher.register(msg.TenguStartDecision)
def handle_tengu_start_decision(
    game: GameInstance, player_id: str, message: msg.TenguStartDecision
):
    game.decide_tengu_start(player_id, message.action)


@dispatcher.register(msg.DwarfKingJoinResponse)
def handle_dwarf_king_join_response(
    game: GameInstance, player_id: str, message: msg.DwarfKingJoinResponse
):
    game.respond_dwarf_king_join(player_id, message.approve)


@dispatcher.register(msg.DwarfKingStartDecision)
def handle_dwarf_king_start_decision(
    game: GameInstance, player_id: str, message: msg.DwarfKingStartDecision
):
    game.decide_dwarf_king_start(player_id, message.action)


@dispatcher.register(msg.YogJoinResponse)
def handle_yog_join_response(
    game: GameInstance, player_id: str, message: msg.YogJoinResponse
):
    game.respond_yog_join(player_id, message.approve)


@dispatcher.register(msg.YogStartDecision)
def handle_yog_start_decision(
    game: GameInstance, player_id: str, message: msg.YogStartDecision
):
    game.decide_yog_start(player_id, message.action)
