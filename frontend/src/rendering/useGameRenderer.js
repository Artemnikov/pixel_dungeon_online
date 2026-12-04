import { useEffect } from 'react';
import { TILE_SIZE, MOVE_DURATION, CAMERA_LERP, FADE_DURATION } from '../constants';
import { DEST_TILE_SIZE } from './sewers/constants';
import { buildWaterClipPaths, drawWaterBackground, getWaterTextureForDepth } from './sewers/draw';
import { drawGrid, drawGridCaps } from './draw/grid';
import { drawCustomTiles, drawCustomWalls } from './draw/customTiles';
import { drawTorches } from './draw/torches';
import { drawTraps } from './draw/traps';
import { drawPlants } from './draw/plants';
import { drawItems } from './draw/items';
import { drawMobs } from './draw/mobs';
import { drawPlayers } from './draw/players';
import { advanceAndDrawProjectiles } from './draw/projectiles';
import { advanceAndDrawMagicMissiles } from './draw/magicMissile';
import { advanceDwarfKingSummons } from './draw/dwarfKingSummons';
import { advanceAndDrawParticles } from './draw/particles';
import { advanceAndDrawStaffAmbient } from './draw/staffAmbient';
import { advanceAndDrawCheckedCells } from './draw/searchEffects';
import { drawWarnedTiles } from './draw/warnedTiles';
import { drawRockfallTargetedCells } from './draw/rockfallTargetedCells';
import { advanceAndDrawFloatingText } from './draw/floatingText';
import { drawTransmuting } from './draw/transmuting';
import { advanceAndDrawFlares } from './draw/flare';
import { advanceAndDrawSpellSprites } from './draw/spellSprite';
import { advanceAndDrawLightning } from './draw/lightning';
import { advanceShieldBreakFx } from './draw/shieldHalo';
import { advanceAndDrawStateEffects } from './draw/states';
import { advanceAndDrawSurprises } from './draw/surprise';
import { advanceAndDrawScreenShake } from './draw/screenShake';
import { advanceAndDrawBeams } from './draw/beam';
import { advanceAndDrawBlobAreas, advanceAndDrawBlobParticles } from './draw/blobArea';
import { advanceSinkDrips } from './draw/sinkDrip';
import { advanceAndDrawWaterRipples } from './draw/waterRipple';
import { advanceHallsSteam } from './draw/hallsSteam';
import { advanceWaterFlow } from './draw/waterFlow';
import { advanceAndDrawFadingTraps } from './draw/fadingTraps';
import { advanceAndDrawAlchemyBubbles } from './draw/alchemyBubbles';
import { drawBombItem } from './draw/bombOverlay';
import { advanceAndDrawFlyingItems } from './draw/flyingItem';
import { advanceAndDrawFloorFade } from './floorTransition';
import { applyMobMotions, drawTargetedCells, parseArgb, tickCellEmitters } from './yogEffects';
import { drawCharHealth } from './draw/charHealth';
import { drawTargetHealthIndicator } from './draw/targetHealthIndicator';
import { drawTargetedCell } from './draw/targetedCell';
import { drawLastTargetCrosshair } from './draw/lastTargetCrosshair';
import { drawWarpBeacon } from './draw/warpBeacon';

export default function useGameRenderer({
  canvasRef,
  grid,
  myPlayerId,
  depth,
  assetImages,
  entitiesRef,
  visionRef,
  openDoorsRef,
  projectilesRef,
  customTilesRef,
  customWallsRef,
  torchesRef,
  mobAnimRef,
  dyingMobsRef,
  playerAnimRef,
  particlesRef,
  searchEffectsRef,
  floatingTextRef,
  screenFlashRef,
  warnedTilesRef,
  rockfallTelegraphRef,
  myPlayerIdRef,
  panOffsetRef,
  cameraLerpRef,
  zoomRef,
  isRefocusingRef,
  isDraggingRef,
  isCameraDetachedRef,
  detachedCameraRef,
  isPinchingRef,
  setCamera,
  transmuteEffectsRef,
  flareEffectsRef,
  spellSpriteEffectsRef,
  lightningRef,
  shieldHaloRef,
  stateEffectsRef,
  magicMissileRef,
  staffAmbientRef,
  surpriseRef,
  flyingItemsRef,
  selectedEnemyIdRef,
  targetingModeRef,
  hoveredCellRef,
  screenShakeRef,
  beamRef,
  blobAreasRef,
  floorFadeRef,
}) {
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    let animationFrameId;

    const waterTex = getWaterTextureForDepth(depth, assetImages.waterFrames);
    const gridBounds = {
      x: 0,
      y: 0,
      w: (grid[0]?.length ?? 0) * DEST_TILE_SIZE,
      h: grid.length * DEST_TILE_SIZE,
    };

    const detachedPlayerPosRef = { current: null };

    const updateAnimations = () => {
      const now = performance.now();
      const allEntities = [
        ...Object.values(entitiesRef.current.players),
        ...Object.values(entitiesRef.current.mobs),
      ];
      allEntities.forEach(entity => {
        if (entity.targetPos && entity.animStartTime != null && entity.animStartPos) {
          // Linear (constant-velocity) interpolation so multi-tile travel glides without the
          // per-tile deceleration micro-stop that easeOut produced at each boundary.
          const duration = entity.moveDuration || MOVE_DURATION;
          const t = Math.min((now - entity.animStartTime) / duration, 1.0);
          entity.renderPos.x = entity.animStartPos.x + (entity.targetPos.x - entity.animStartPos.x) * t;
          entity.renderPos.y = entity.animStartPos.y + (entity.targetPos.y - entity.animStartPos.y) * t;
          if (t >= 1.0) {
            entity.renderPos.x = entity.targetPos.x;
            entity.renderPos.y = entity.targetPos.y;
          }
        }
        if (entity.fadeStartTime != null && entity.fadeStartAlpha != null && entity.fadeTargetAlpha != null) {
          const ft = Math.min((now - entity.fadeStartTime) / FADE_DURATION, 1.0);
          entity.fadeAlpha = entity.fadeStartAlpha + (entity.fadeTargetAlpha - entity.fadeStartAlpha) * ft;
          if (ft >= 1.0) entity.fadeStartTime = null;
        }
      });
      applyMobMotions(entitiesRef.current.mobs, now);
    };

    const render = () => {
      if (grid.length === 0) return;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.imageSmoothingEnabled = false;
      updateAnimations();

      const rect = canvas.getBoundingClientRect();
      const lw = rect.width, lh = rect.height;

      if (isRefocusingRef.current) {
        panOffsetRef.current.x += (0 - panOffsetRef.current.x) * CAMERA_LERP;
        panOffsetRef.current.y += (0 - panOffsetRef.current.y) * CAMERA_LERP;
        if (Math.abs(panOffsetRef.current.x) < 0.5 && Math.abs(panOffsetRef.current.y) < 0.5) {
          panOffsetRef.current = { x: 0, y: 0 };
          isRefocusingRef.current = false;
        }
      }

      let cameraX = 0;
      let cameraY = 0;
      const myPlayer = entitiesRef.current.players[myPlayerIdRef.current];

      if (myPlayer) {
        const gridCols = grid[0]?.length ?? 0;
        const gridRows = grid.length;
        const z = zoomRef.current;

        const playerTile = myPlayer.targetPos || myPlayer.renderPos;
        if (isCameraDetachedRef.current) {
          if (detachedPlayerPosRef.current &&
              (detachedPlayerPosRef.current.x !== playerTile.x || detachedPlayerPosRef.current.y !== playerTile.y)) {
            isCameraDetachedRef.current = false;
            panOffsetRef.current = { x: 0, y: 0 };
          }
        }
        detachedPlayerPosRef.current = playerTile;

        if (isCameraDetachedRef.current) {
          cameraX = detachedCameraRef.current.x;
          cameraY = detachedCameraRef.current.y;
        } else {
          cameraX = myPlayer.renderPos.x * TILE_SIZE - lw / 2 + TILE_SIZE / 2 + panOffsetRef.current.x;
          cameraY = myPlayer.renderPos.y * TILE_SIZE - lh / 2 + TILE_SIZE / 2 + panOffsetRef.current.y;
        }

        const PAN_BORDER = 3;
        const halfW = (PAN_BORDER * (lw / 2 - TILE_SIZE / 2)) / z;
        const halfH = (PAN_BORDER * (lh / 2 - TILE_SIZE / 2)) / z;
        cameraX = Math.max(-halfW, Math.min(cameraX, gridCols * TILE_SIZE - lw / z + halfW));
        cameraY = Math.max(-halfH, Math.min(cameraY, gridRows * TILE_SIZE - lh / z + halfH));

        if (isCameraDetachedRef.current) {
          detachedCameraRef.current.x = cameraX;
          detachedCameraRef.current.y = cameraY;
        }

        if (isDraggingRef.current || isPinchingRef?.current) {
          cameraLerpRef.current.x = cameraX;
          cameraLerpRef.current.y = cameraY;
        } else {
          cameraLerpRef.current.x += (cameraX - cameraLerpRef.current.x) * CAMERA_LERP;
          cameraLerpRef.current.y += (cameraY - cameraLerpRef.current.y) * CAMERA_LERP;
        }
      }

      setCamera({ x: cameraLerpRef.current.x, y: cameraLerpRef.current.y });

      ctx.save();
      ctx.scale(canvas.width / lw, canvas.height / lh);
      const z = zoomRef.current;
      ctx.translate(lw / 2, lh / 2);
      ctx.scale(z, z);
      ctx.translate(-lw / 2, -lh / 2);
      ctx.translate(-cameraLerpRef.current.x, -cameraLerpRef.current.y);
      advanceAndDrawScreenShake(ctx, { shakeRef: screenShakeRef });

      // The animated water scroll stays limited to cells in direct LOS. Water
      // beyond LOS is drawn as flat, calm dark water — no flowing texture, no
      // scroll — so no water animation is ever visible out of sight.
      const waterPaths = buildWaterClipPaths(grid, visionRef.current);
      drawWaterBackground(ctx, waterTex, waterPaths.visible, waterPaths.hidden, gridBounds, performance.now());
      drawGrid(ctx, { grid, depth, assetImages, visionRef, openDoorsRef });
      drawCustomTiles(ctx, { customTiles: customTilesRef.current, assetImages, visionRef });
      drawTraps(ctx, { entitiesRef, visionRef, assetImages, grid });
      drawPlants(ctx, { entitiesRef, visionRef, assetImages, grid });
      advanceAndDrawBlobAreas(ctx, { blobAreasRef, visionRef });
      advanceAndDrawBlobParticles(ctx, { blobAreasRef, visionRef, particlesRef, entitiesRef });
      advanceSinkDrips({ grid, depth, visionRef, particlesRef });
      advanceAndDrawWaterRipples(ctx, { assetImages, visionRef });
      advanceHallsSteam({ grid, depth, visionRef, particlesRef });
      advanceWaterFlow({ grid, visionRef, particlesRef });
      if (warnedTilesRef) drawWarnedTiles(ctx, { ref: warnedTilesRef });
      if (rockfallTelegraphRef) drawRockfallTargetedCells(ctx, { rockfallTelegraphRef, particlesRef, visionRef, assetImages });
      drawTargetedCells(ctx, { assetImages, visionRef });
      tickCellEmitters(particlesRef);
      drawItems(ctx, { entitiesRef, visionRef, assetImages });
      drawMobs(ctx, { entitiesRef, visionRef, assetImages, mobAnimRef, dyingMobsRef, shieldFxRef: shieldHaloRef, particlesRef, myPlayerId });
      drawCharHealth(ctx, { entitiesRef, visionRef });
      drawTargetHealthIndicator(ctx, { entitiesRef, visionRef, selectedEnemyIdRef });
      drawPlayers(ctx, { entitiesRef, visionRef, assetImages, playerAnimRef, myPlayerId, shieldFxRef: shieldHaloRef });
      drawCustomWalls(ctx, { customWalls: customWallsRef.current, assetImages, visionRef });
      drawTorches(ctx, { torches: torchesRef.current, assetImages, visionRef });
      advanceAndDrawStaffAmbient(ctx, staffAmbientRef, entitiesRef, visionRef, myPlayerId);
      advanceAndDrawAlchemyBubbles(ctx, { grid, visionRef, assetImages });
      drawGridCaps(ctx, { grid, depth, assetImages, visionRef, openDoorsRef });
      drawTargetedCell(ctx, { hoveredCellRef, assetImages });
      drawWarpBeacon(ctx, { entitiesRef, myPlayerId, depth });
      drawLastTargetCrosshair(ctx, { targetingModeRef, selectedEnemyIdRef, entitiesRef, visionRef, assetImages });
      advanceAndDrawCheckedCells(ctx, { ref: searchEffectsRef });
      advanceDwarfKingSummons({ entitiesRef, particlesRef, visionRef });
      advanceAndDrawParticles(ctx, { particlesRef, assetImages, visionRef });
      advanceAndDrawFlares(ctx, { flareRef: flareEffectsRef });
      advanceAndDrawSpellSprites(ctx, { spellSpriteRef: spellSpriteEffectsRef, assetImages });
      advanceAndDrawFloatingText(ctx, { floatingTextRef });
      advanceAndDrawSurprises(ctx, { surpriseRef });
      advanceShieldBreakFx(ctx, shieldHaloRef);
      advanceAndDrawStateEffects(ctx, { stateEffectsRef });
      drawTransmuting(ctx, { transmuteEffectsRef, assetImages });
      advanceAndDrawProjectiles(ctx, { projectilesRef, assetImages });
      advanceAndDrawMagicMissiles(ctx, magicMissileRef, particlesRef);
      advanceAndDrawBeams(ctx, { beamRef, assetImages });
      advanceAndDrawLightning(ctx, { lightningRef });
      advanceAndDrawFadingTraps(ctx, assetImages, { visionRef });
      drawBombItem(ctx, assetImages, { visionRef });

      ctx.restore();

      // Flying item pickup animation: screen-space (flies to inventory button).
      advanceAndDrawFlyingItems(ctx, canvas, { flyingItemsRef, cameraLerpRef, zoomRef, assetImage: assetImages.items });

      // Screen flash (SPD PixelScene.Fader): a full-screen colour block whose
      // alpha falls linearly to 0 over the flash; light mode blends additively.
      // Without a colour it is the original quick white Retribution flash.
      if (screenFlashRef?.current?.until > performance.now()) {
        const flash = screenFlashRef.current;
        const remaining = flash.until - performance.now();
        ctx.save();
        if (flash.color != null) {
          const { r, g, b, a } = parseArgb(flash.color);
          const total = flash.durationMs || 1000;
          ctx.globalCompositeOperation = flash.light ? 'lighter' : 'source-over';
          ctx.fillStyle = `rgba(${r},${g},${b},${a * Math.max(0, remaining / total)})`;
        } else {
          const alpha = Math.min(remaining / 100, 1) * 0.5;
          ctx.fillStyle = `rgba(255,255,255,${alpha})`;
        }
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.restore();
      }

      // Floor transition fade (black-out/hold/black-in overlay).
      advanceAndDrawFloorFade(ctx, canvas, { fadeRef: floorFadeRef });

      // Vision loss: when the local player is dead, dim the screen but keep the
      // world visible so they can still spectate (alpha ramps 0 -> 0.55 over 2s).
      const me = entitiesRef.current.players[myPlayerIdRef.current];
      if (me && me.is_downed) {
        const elapsed = performance.now() - (me.deathStart || performance.now());
        const alpha = Math.min(elapsed / 2000, 1) * 0.55;
        ctx.fillStyle = `rgba(0, 0, 0, ${alpha})`;
        ctx.fillRect(0, 0, canvas.width, canvas.height);
      }

      animationFrameId = requestAnimationFrame(render);
    };

    render();
    return () => cancelAnimationFrame(animationFrameId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [grid, myPlayerId, assetImages, depth]);
}
