# Stem-related modules
import cadquery as cq
from loguru import logger
from typing import cast

# NOTES
    # Some of the stem arguments are unused.  They're there in case we need to use them in the future (e.g. dish_tilt might be taken into account in the future if we need to make the underside of keycaps tilted).
    # Alps stabilizer stem notes:
    #     4.15 x 5.15 outer edges of the rectangle insert
    #     about 1.01 thick rim
    #     insert can go in about 4mm i think

# Cherry constants (not all used; many are here "just in case")
CHERRY_SWITCH_LENGTH = 15.6
CHERRY_SWITCH_WIDTH = 15.6
CHERRY_CYLINDER_DIAMETER = 5.47
CHERRY_STEM_HEIGHT = 4.5 # How far the underside of the keycap extends into the stem()
CHERRY_CROSS_X_THICKNESS = 1.3 # Width of the - in the +
CHERRY_CROSS_Y_THICKNESS = 1.1 # Width of the - in the |
CHERRY_CROSS_LENGTH = 4 # Length of the - and the | in the +
CHERRY_BOX_STEM_WIDTH = 6.5 # Outside dimensions of a box-style stem
CHERRY_BOX_STEM_LENGTH = 6.5

# Alps constants
ALPS_STEM_LENGTH = 4.5
ALPS_STEM_WIDTH = 2.3
ALPS_STEM_DEPTH = 3.5 # How far it goes into the switch
ALPS_STEM_OUTSIDE_LENGTH = 6.5 # Part that stops the stem from going any further into the switch
ALPS_STEM_OUTSIDE_WIDTH = 5 # Ditto
ALPS_STEM_INSIDE_LENGTH = 2.6 # Only for SKFL
ALPS_STEM_INSIDE_WIDTH = 0.9 # Ditto


def cherry_cross(cross_height:float, tolerance:float = 0.1, base_z:float = 0.0):
    '''
    This makes the + bit that slides *in* to a Cherry MX style keycap
    * cross_height: How tall the cross is
    * tolerance: How much *thicker* the cross will be rendered
    * base_z: Z of the cross entrance (the bottom face of the stem it is cut from)
    '''
    depth:float = cross_height
    logger.debug(f"Generating cherry cross with depth {depth} and tolerance {tolerance}")

    # Start the cross 0.5 mm below its entrance so that cutting it out of the
    # stem always overshoots the bottom face (no coplanar faces to graze)
    plane = cq.Plane(origin=(0, 0, base_z - 0.5))

    cross = (
        cq.Workplane(plane)
        .box(
            CHERRY_CROSS_Y_THICKNESS + tolerance * 2,
            CHERRY_CROSS_LENGTH + tolerance / 4,
            depth + 0.5,
            centered=(True, True, False)
        )
        .union(
            cq.Workplane(plane)
            .box(
                CHERRY_CROSS_LENGTH + tolerance,
                CHERRY_CROSS_X_THICKNESS + tolerance,
                depth + 0.5,
                centered=(True, True, False)
            )
        )
    )
    return cross

def upper_edge_fillet_selector(stem:cq.Workplane) -> cq.selectors.Selector:
    vals = stem.vals()
    if len(vals) != 1:
        raise ValueError(f"upper_edge_fillet_selector expects a single solid stem, got {len(vals)}")
    shape = cast(cq.Shape, vals[0])
    bb = shape.BoundingBox()
    logger.debug(f"{bb.xmin}, {bb.xmax}")
    logger.debug(f"{bb.ymin}, {bb.ymax}")
    logger.debug(f"{bb.zmin}, {bb.zmax}")

    logger.debug(f"{bb.xlen}, {bb.ylen}, {bb.zlen}")

    # Selector is A-B=C
    boxOffset = 0.01
    selectorA = cq.selectors.BoxSelector(
        (bb.xmin-boxOffset, bb.ymin - boxOffset, bb.zmax -boxOffset),
        (bb.xmax+boxOffset, bb.ymax + boxOffset, bb.zmax +boxOffset)
        )

    selectorB = cq.selectors.BoxSelector(
        (bb.xmin+boxOffset, bb.ymin + boxOffset, bb.zmax -boxOffset),
        (bb.xmax-boxOffset, bb.ymax - boxOffset, bb.zmax +boxOffset)
        )

    selector = cq.selectors.SubtractSelector(selectorA, selectorB)

    return selector

def stem_box_cherry(
    cross_height: float, # Height of the cross to accommodate the switch stem
    stem_height: float,
    stem_inset: float,
    outside_tolerance_x: float = 0.2,
    outside_tolerance_y: float = 0.2,
    inside_tolerance: float = 0.25,
    stem_corner_radius: float = 0.5,
) -> cq.Workplane:
    """
    Generates a Cherry MX-style box stem.

    Args:
        cross_height (float): Height of the cross to accommodate the switch stem.
        stem_height (float): Total height of the stem.
        stem_inset (float): How far the stem is inset into the keycap.
        outside_tolerance_x (float, optional): Tolerance for the outside width of the stem. Defaults to 0.2.
        outside_tolerance_y (float, optional): Tolerance for the outside length of the stem. Defaults to 0.2.
        inside_tolerance (float, optional): Tolerance for the inside dimensions of the cross. Defaults to 0.25.
        stem_corner_radius (float, optional): Radius for filleting the corners of the stem. Defaults to 0.5.

    Returns:
        CadQuery Workplane containing the stem solid.
    """

    length = CHERRY_CYLINDER_DIAMETER - outside_tolerance_x * 2
    width = CHERRY_CYLINDER_DIAMETER - outside_tolerance_y * 2

    logger.debug(f"Stem height: {stem_height}")

    stem = (
        cq.Workplane(cq.Plane(origin=(0, 0, stem_inset)))
        .box(
            length,
            width,
            stem_height,
            centered=(True, True, False)
        )
        .edges("|Z")
        .fillet(stem_corner_radius)
    )

    cross = cherry_cross(
        tolerance=inside_tolerance,
        cross_height=cross_height,
        base_z=stem_inset,
    )

    # Remove the cross from the stem to create the final shape
    stem = stem.cut(cross)

    # Fillet the cross entrance. The inner wire of the stem's bottom (<Z) face is
    # exactly the cross outline, so this selects only the entrance edges without
    # relying on edge lengths or tangent directions.
    bottom_face = cast(cq.Face, stem.faces("<Z").val())
    entrance_edges = [
        cast(cq.Edge, edge)
        for wire in bottom_face.innerWires()
        for edge in wire.Edges()
    ]
    logger.debug(f"Cross entrance edges: {len(entrance_edges)}")
    if not entrance_edges:
        raise ValueError("No cross entrance edges found on the stem's bottom face")

    stem = stem.newObject(entrance_edges).fillet(0.3)

    # Sanity check: the stem must still be a single valid solid
    solids = stem.solids().vals()
    if len(solids) != 1 or not stem.val().isValid():
        raise ValueError(
            f"Generated stem is invalid: {len(solids)} solid(s), valid={stem.val().isValid()}"
        )

    return stem


# stem = stem_box_cherry(stem_inset=1)

# TODO port the other stem types (alps, etc.)
