from ..utilities import KEY_UNIT, KEY_OFFSET, KEYCAP_ID, SUPPORT_BLOCKER_ID
from ..stems import stabilizers_iso, stem_box_cherry, upper_edge_fillet_selector
import cadquery as cq
from loguru import logger
from typing import cast
from .red_calculator import reduction_calculation

DEFAULT_BOTTOM_WIDTH = 1.25
SKINNY_BOTTOM_WIDTH = 1
ISO_ENTER_UP_DOWN_DIFF = 0.25

def _iso_enter_path(unit:float, skinny:bool = False):
    '''  * This function returns the iso enter path, centered on the stem origin
    * 
                                    w_up                          
                  ---------------------------------------      
              |   +-------------------------------------+    | 
              |   |D                                   C|    | 
              |   |                                     |    | 
              |   |                                     |    | 
        h_up  |   |                                     |    | 
              |   |                                     |    | 
              |   |                                     |    | 
              |   |E         F                          |    | 
              |   +---------+                           |    | 
                            |                           |    | 
                            |                           |    |  h_tot
                            |                           |    | 
                            |                           |    | 
                            |                           |    | 
                            |                           |    | 
                            |                           |    | 
                            |                           |    | 
                            |                           |    | 
                            |                           |    | 
                            |                           |    | 
                            |A                         B|    | 
                            +---------------------------+    | 

                            +----------------------------
                                    w_down
    For standard enter:
    w_up = 1.5 u ≈ 28.6 mm
    w_down = 1.25 u ≈ 23.8 mm
    h_up = 1 u ≈ 19.05 mm
    h_tot = 2 u ≈ 38.1 mm

    For skinny enter:
    w_up = 1.25 u ≈ 23.8 mm
    w_down = 1 u ≈ 19.05 mm
    h_up = 1 u ≈ 19.05 mm
    h_tot = 2 u ≈ 38.1 mm
    '''

    bottom_width = SKINNY_BOTTOM_WIDTH if skinny else DEFAULT_BOTTOM_WIDTH
    x_center = bottom_width * unit / 2
    y_center = unit

    sketch = cq.Sketch().polygon([
        (0+KEY_OFFSET-x_center, 0+KEY_OFFSET-y_center), # A
        (bottom_width*unit-KEY_OFFSET-x_center, 0+KEY_OFFSET-y_center), # B
        (bottom_width*unit-KEY_OFFSET-x_center, 2 * unit-KEY_OFFSET-y_center), # C
        (-(ISO_ENTER_UP_DOWN_DIFF * unit)+KEY_OFFSET-x_center, 2 * unit-KEY_OFFSET-y_center), # D
        (-(ISO_ENTER_UP_DOWN_DIFF * unit)+KEY_OFFSET-x_center, unit+KEY_OFFSET-y_center), # E
        (0+KEY_OFFSET-x_center, unit+KEY_OFFSET-y_center), # F
    ])
    return sketch


def iso_enter_solid(
    top_difference:float, # How much smaller the top of the keycap is compared to the bottom
    cross_height:float, # Height of the cross to accommodate the switch stem
    heightZ:float, # key height
    wall_thickness:float, # thickness of the keycap walls
    dish_thickness:float, # How much material under dish
    stem_inside_tolerance:float, # Tolerance for the stem inside the keycap
    preprocessing:bool, # If True, will add support blockers
    tapering_curve:float|None = None, # if None no tapering will be applied
    skinny:bool = False, # whether to use the skinny enter dimensions
    xy_offset:tuple[float, float] = (0, 0), # xy offset of top layer 
    upper_fillet:float = 0, # fillet radius of top edges
    side_fillet:float = 0, # fillet radius of side edges
    stem_inset:float = 0,
    stem_type:str = "box_cherry",
):
    '''
    Module to create the iso enter solid
    Parameters:
    - base_unit: base layer value of u(nit) in mm (required)
    - top_unit: top layer value of u(nit) in mm if different from base layer (optional; if not provided, it will be the same as base_unit)
    - height: solid height (z offset of top layer) (required)
    - skinny: whether to use the skinny enter dimensions (optional; default: false)
    - xy_offset: xy offset of top layer (optional; default: [0, 0])
    - fillet_radius_base: fillet radius of base (required)
    - fillet_radius_top: fillet radius of top
    - n_layers: number of layers for the loft (higher = smoother but slower) (required)
    - $fn: Number of fragments for rounded corners (high = smoother) (optional; default: 64)
    '''
    top_x = xy_offset[0]
    top_y = xy_offset[1]
    baseU = KEY_UNIT
    top_difference = top_difference / 2
    topU = baseU - top_difference

    center_top = (top_difference / 2, top_difference)
    topLayerOffset = (top_x + center_top[0], top_y + center_top[1])


    result = cq.Workplane("XY")
    assy = cq.Assembly() # Returned assembly

    if tapering_curve is None:
        s1 = _iso_enter_path(baseU, skinny)
        s2 = _iso_enter_path(topU, skinny)

        result = (
            result
            .placeSketch(s1, s2.moved(x=topLayerOffset[0], y=topLayerOffset[1], z=heightZ))
            .loft()
        )
    else:
        pass
        # TODO fix code to implement xy_offset for tapering_curve and final layer

        sketchList:list[cq.Sketch] = []
        iterations = int(heightZ) + 1
        logger.debug(f"height: {heightZ}, iterations: {iterations}, tapering_curve: {tapering_curve}")

        for i in range(0, iterations):
            reduction = reduction_calculation(i, tapering_curve, iterations)
            logger.debug(f"i: {i}, reduction: {reduction}")
            curve_val = (top_difference - reduction) * (i/iterations)
            sizeX = baseU - curve_val
            logger.debug(f"i: {i}, sizeX: {sizeX}")

            layerX = curve_val/2
            layerY = curve_val/2
            sketch = _iso_enter_path(sizeX, skinny).moved(x=layerX, y=layerY, z=i)
            sketchList.append(sketch)

        # Place the final sketch
        if not heightZ.is_integer(): # If heightZ is not an integer, we need to add the final sketch
            finalSketch = _iso_enter_path(topU, skinny).moved(x=topLayerOffset[0], y=topLayerOffset[1], z=heightZ)
            sketchList.append(finalSketch)

        logger.debug(sketchList)

        result = result.placeSketch(*sketchList)
        result = result.loft()

    # Fillet the outer side edges of the loft in a single call before shelling.
    # Doing this on the solid (rather than the sketches) keeps the shell stable
    # across the tapered side surfaces and avoids any post-shell edge handles.
    if side_fillet > 0:
        result = result.edges("not(<Z)").edges("not(>Z)").fillet(side_fillet)

    # TODO port dish code from OpenSCAD script

    stem = None
    stem_height = heightZ - dish_thickness - stem_inset
    logger.debug(f"stem_height: {stem_height}, heightZ: {heightZ}, dish_thickness: {dish_thickness}, stem_inset: {stem_inset}")
    if stem_height < 4:
        raise ValueError(f"Stem height is too small ({stem_height}). Consider increasing the keycap height or reducing the dish thickness.")
    
    match stem_type:
        case "box_cherry":
            stem = stem_box_cherry(
                    stem_inset=stem_inset,
                    cross_height=cross_height,
                    stem_height= stem_height,
                    inside_tolerance=stem_inside_tolerance,
                    )
        
        case "round_cherry":
            # TODO implement
            logger.warning("Round cherry stem not implemented yet.")

        case "alps":
            # TODO implement
            logger.warning("Alps stem not implemented yet.")

        case _:
            raise ValueError(f"Invalid stem_type: {stem_type}")



    # Dish thickness
    boxHeight = dish_thickness
    boxPositionZ = stem_height + stem_inset + boxHeight/2
    box  = cq.Workplane("XY").box(
                baseU*2,
                baseU*2,
                boxHeight,
                centered=True
            ).translate((0, 0, boxPositionZ))

    if stem is not None:
        res = box.union(stem)

        # Keep the outer loft and shell the keycap inward first. Using a negative
        # thickness guarantees a positive wall_thickness never shells outward.
        outer_loft = result
        wall = abs(wall_thickness)
        result = outer_loft.faces("<Z").shell(-abs(wall_thickness), kind="arc")

        # Apply fillet to the edges of the stem cut that are nearest to the top of the keycap
        selector = upper_edge_fillet_selector(stem)
        res = res.edges(selector).fillet(1)

        # Create stabilizer stems, combine them into a single compound and union once
        stabilizersPosList:list[tuple[float, float]] = stabilizers_iso()
        stabilizer_stems = [
            stem.translate((pos[0], pos[1], 0)) for pos in stabilizersPosList
        ]
        res = res.union(
            cq.Compound.makeCompound([s.val() for s in stabilizer_stems])
        )
        for stabilizer_stem in stabilizer_stems:
            selector = upper_edge_fillet_selector(stabilizer_stem)
            # Apply fillet
            res = res.edges(selector).fillet(1)

        # Trim the dish ceiling and stem bosses against an inset cavity rather than
        # the exact outer skin. This embeds them ~0.5 mm into the inner wall without
        # ever touching or protruding through the outer skin.
        inner_wall = outer_loft.faces("<Z").shell(
            -max(0.1, wall - 0.5), kind="arc"
        )
        inner_solid = outer_loft.cut(inner_wall)

        # Create the outer box used for the negative and trim against the inset cavity
        outerBox  = cq.Workplane("XY").box(
            baseU*4,
            baseU*4,
            heightZ*2,
            centered=True
        )
        negativeShape = outerBox.cut(inner_solid)
        stem_cut = res.cut(negativeShape)

        # Combine the keycap with the trimmed stem and box
        result = result.union(stem_cut)

        # Apply the upper fillet to the upper edges of the keycap
        if upper_fillet > 0:
            result = result.edges(">Z").fillet(upper_fillet)

        # Topology check before adding the keycap to the assembly
        solid_count = len(result.solids().vals())
        assert solid_count == 1, f"Keycap should be a single solid, got {solid_count}"
        assert result.val().isValid(), "Keycap solid is not valid"

        # Add to result assembly
        assy.add(result, name=KEYCAP_ID, color=cq.Color("yellow"))

        if preprocessing:
            stabilizersPosList.append((0, 0)) # Add the center stem position for the main stem
            # Add support blockers to the assembly
            bbox = cast(cq.Shape, stem.val()).BoundingBox()
            blocker = (
                cq.Workplane("XY")
                .box(
                    bbox.xmax - bbox.xmin,
                    bbox.ymax - bbox.ymin,
                    stem_height,
                )
                .translate((0, 0, stem_height /2 + stem_inset + 0.1))
            )
            for i, pos in enumerate(stabilizersPosList):
                assy.add(
                    blocker,
                    name=f"{SUPPORT_BLOCKER_ID}{i}",
                    color=cq.Color(1.0, 0.0, 0.0, 0.4), # Transparent red color
                    loc=cq.Location((pos[0], pos[1], 0)),
                    )

    return assy