"""Build profile. Public source builds always keep the historical open mode.
Only scripts/privater_verkaufsstand.py writes True into an isolated copy.
No runtime environment variable changes this immutable package decision.
"""
VERKAUFSBUILD = False
