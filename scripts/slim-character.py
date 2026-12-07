#!/usr/bin/env python3
"""Slim a D&D Beyond character export down to what the character sheet uses.

The raw export carries personal data that must not be published: the D&D
Beyond account's username and user ID, the campaign's DM and every other
player's username and user ID, avatar and character links. It is also
~470 KB, most of which the sheet never reads.

This keeps only an allowlist of fields (SCHEMA below), so anything D&D Beyond
adds to its exports later is dropped unless it is added here on purpose.

Usage:
    python3 scripts/slim-character.py ~/Downloads/export.json darkstone.json

Keep the raw export outside the repository: only the slimmed file is
published. The input may be the API response ({"data": {...}}) or the
character object itself.
"""

import json
import sys

# Leaf fields are True; nested objects are dicts; lists of objects are a
# one-element list holding the schema for each element.
MODIFIER = {
    "type": True, "subType": True, "value": True, "statId": True,
    "componentId": True, "requiresAttunement": True, "friendlySubtypeName": True,
}

DICE = {"diceString": True}

DESCRIBED = {
    "id": True, "name": True, "description": True, "snippet": True,
    "hideInSheet": True, "displayOrder": True,
}

SPELL = {
    "prepared": True, "alwaysPrepared": True, "componentId": True,
    "limitedUse": {"maxUses": True, "resetType": True},
    "activation": {"activationTime": True, "activationType": True},
    "range": {"origin": True, "rangeValue": True, "aoeType": True, "aoeValue": True},
    "definition": {
        "name": True, "level": True, "concentration": True, "ritual": True,
        "components": True, "componentsDescription": True,
        "requiresSavingThrow": True, "saveDcAbilityId": True, "requiresAttackRoll": True,
        "activation": {"activationTime": True, "activationType": True},
        "range": {"origin": True, "rangeValue": True, "aoeType": True, "aoeValue": True},
        "modifiers": [{
            "type": True, "friendlySubtypeName": True, "restriction": True,
            "die": DICE,
            "atHigherLevels": {"higherLevelDefinitions": [{"level": True, "dice": DICE}]},
        }],
    },
}

STAT = [{"id": True, "value": True}]

SCHEMA = {
    "name": True, "gender": True, "faith": True, "age": True, "hair": True,
    "eyes": True, "skin": True, "height": True, "weight": True,
    "inspiration": True, "currentXp": True, "alignmentId": True,
    "baseHitPoints": True, "bonusHitPoints": True, "overrideHitPoints": True,
    "removedHitPoints": True, "temporaryHitPoints": True,
    "stats": STAT, "bonusStats": STAT, "overrideStats": STAT,
    "background": {
        "definition": {"name": True},
        "customBackground": {"name": True},
    },
    "race": {
        "fullName": True, "baseName": True,
        "weightSpeeds": {"normal": {"walk": True}},
        "racialTraits": [{"definition": DESCRIBED}],
    },
    "traits": {
        "personalityTraits": True, "ideals": True, "bonds": True,
        "flaws": True, "appearance": True,
    },
    "notes": {
        "backstory": True, "allies": True, "organizations": True,
        "enemies": True, "otherNotes": True,
    },
    "inventory": [{
        "id": True, "equipped": True, "isAttuned": True, "quantity": True,
        "containerEntityId": True,
        "definition": {
            "id": True, "name": True, "type": True, "filterType": True,
            "magic": True, "rarity": True, "canAttune": True, "isContainer": True,
            "weight": True, "bundleSize": True,
            "armorClass": True, "armorTypeId": True, "strengthRequirement": True,
            "categoryId": True, "attackType": True, "range": True, "longRange": True,
            "damage": DICE, "fixedDamage": True, "damageType": True,
            "properties": [{"name": True}],
            "grantedModifiers": [{
                "type": True, "subType": True, "value": True, "dice": DICE,
                "restriction": True, "requiresAttunement": True, "friendlySubtypeName": True,
            }],
        },
    }],
    "currencies": {"cp": True, "sp": True, "ep": True, "gp": True, "pp": True},
    "classes": [{
        "level": True, "hitDiceUsed": True,
        "definition": {
            "name": True, "hitDice": True, "spellCastingAbilityId": True,
            "spellRules": {"multiClassSpellSlotDivisor": True, "levelSpellSlots": True},
        },
        "subclassDefinition": {"name": True},
        "classFeatures": [{"definition": {
            **DESCRIBED, "requiredLevel": True, "isSubClassFeature": True,
        }}],
    }],
    "feats": [{"definition": {
        "id": True, "name": True, "description": True, "snippet": True,
        "categories": [{"tagName": True}],
    }}],
    "conditions": [{"id": True, "level": True}],
    "deathSaves": {"successCount": True, "failCount": True},
    "spellSlots": [{"level": True, "used": True}],
    "classSpells": [{"spells": [SPELL]}],
    "spells": {source: [SPELL] for source in ("race", "class", "background", "item", "feat")},
    "options": {source: [{"componentId": True, "definition": {"name": True}}] for source in ("class", "feat")},
    "actions": {source: [{
        "componentId": True,
        "limitedUse": {"maxUses": True, "numberUsed": True, "resetType": True},
    }] for source in ("race", "class", "background", "item", "feat")},
    "modifiers": {source: [MODIFIER] for source in ("race", "class", "background", "item", "feat", "condition")},
}


def pick(value, schema):
    if schema is True or value is None:
        return value
    if isinstance(schema, list):
        return [pick(item, schema[0]) for item in value] if isinstance(value, list) else None
    if isinstance(schema, dict):
        if not isinstance(value, dict):
            return None
        return {key: pick(value[key], sub) for key, sub in schema.items() if key in value}
    raise ValueError(f"bad schema: {schema!r}")


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dest = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        raw = json.load(f)
    character = raw.get("data", raw) if isinstance(raw, dict) else raw
    if not isinstance(character, dict) or "stats" not in character:
        sys.exit(f"{src}: not a D&D Beyond character export")
    slim = pick(character, SCHEMA)
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(slim, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"{src} -> {dest}: {len(json.dumps(raw)) // 1024} KB -> {len(json.dumps(slim)) // 1024} KB")


if __name__ == "__main__":
    main()
