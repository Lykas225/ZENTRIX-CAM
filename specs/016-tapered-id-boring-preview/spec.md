# Feature Specification: Linear Tapered ID Boring Preview

**Feature ID:** 016  
**Status:** Implemented in geometric preview; automated verification pending

## Goal

Add multi-pass linear internal taper boring for an existing cylindrical pre-bore. The user defines the finished bore diameter at the front face and at the end of the configured bore depth.

## Functional requirements

- Preserve the existing cylindrical ID path when the rear diameter is omitted or equals the front diameter.
- Validate both finished diameters against the initial pre-bore, stock envelope and minimum wall thickness.
- Calculate radial roughing increments at both endpoints, bounded by the maximum radial depth per pass.
- Support a separate finishing allowance and feed at both endpoints.
- Enter and retract only through the manually specified pre-bore; rapid moves remain axis-aligned.
- Reuse the axisymmetric remaining-stock simulator to interpolate the diagonal ID profile.
- Persist the rear diameter in the zcam operation record and restore legacy records as cylindrical ID.
- Block tapered ID from the generic FANUC turning post, which currently allows simultaneous X/Z only for OD.

## Safety and scope limits

This is a sampled axisymmetric geometric preview. It does not recognize the pre-bore from CAD, model tool nose radius, holder/turret swept volumes, collision envelopes or machine kinematics. Tapered ID NC export remains blocked until a taper-specific post is implemented and independently validated.
