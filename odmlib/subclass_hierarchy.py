"""The SubClass hierarchy of a dataset ``Class``, defined by ``SubClass/@ParentClass``.

Define-XML 2.1 (``def:Class``/``def:SubClass``) and ODM 2.0 (``Class``/``SubClass``)
model the hierarchy the same flat way: ``SubClass`` is an empty element, and a nested
or multi-level SubClass names its parent in ``ParentClass``. Both specs say: "For a
nested or multi-level SubClass, the ParentClass attribute is used to define the
hierarchy." A SubClass without ``ParentClass`` sits directly beneath the Class::

    <def:Class Name="BASIC DATA STRUCTURE">
      <def:SubClass Name="TIME-TO-EVENT"/>
      <def:SubClass Name="MEDICAL DEVICE TIME-TO-EVENT" ParentClass="TIME-TO-EVENT"/>
    </def:Class>

The model classes expose this module as ``Class.subclass_tree()`` and
``SubClass.parent_chain(klass)``; the business rules ``ODM20-SC01/SC02`` and
``DEF21-SC01/SC02`` use :func:`find_cycles`. Everything here reads ``__dict__`` only,
so it never creates an empty ``SubClass`` list on the element it inspects.

.. versionadded:: 0.3.0
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from odmlib.exceptions import OdmlibValidationError


def _subclasses(klass: Any) -> List[Any]:
    return list(klass.__dict__.get("SubClass") or ())


def _name(element: Any) -> Optional[str]:
    name: Optional[str] = element.__dict__.get("Name")
    return name


def parent_links(klass: Any) -> Dict[Optional[str], Optional[str]]:
    """``{SubClass name: parent name}``, in document order.

    The parent is ``ParentClass``, or the Class's own name when ``ParentClass`` is
    absent. A repeated SubClass name keeps its first entry.
    """
    class_name = _name(klass)
    links: Dict[Optional[str], Optional[str]] = {}
    for sub in _subclasses(klass):
        links.setdefault(_name(sub), sub.__dict__.get("ParentClass") or class_name)
    return links


def find_cycles(klass: Any) -> List[List[Any]]:
    """Every cycle in the ``ParentClass`` links, each as ``[a, b, ..., a]``, reported once."""
    links = parent_links(klass)
    cycles: List[List[Any]] = []
    seen: set = set()
    for start in links:
        chain: List[Any] = []
        node: Any = start
        while node in links and node not in chain:
            chain.append(node)
            node = links[node]
        if node in chain:
            cycle = chain[chain.index(node):]
            if frozenset(cycle) not in seen:
                seen.add(frozenset(cycle))
                cycles.append(cycle + [node])
    return cycles


def _checked_links(klass: Any) -> Dict[Optional[str], Optional[str]]:
    """:func:`parent_links`, raising if the hierarchy cannot be built unambiguously."""
    class_name = _name(klass)
    names = [_name(sub) for sub in _subclasses(klass)]
    duplicates = sorted({n for n in names if names.count(n) > 1 and n is not None})
    hint = ("Run the business rules (create_rule_checker('define_2_1') or "
            "create_rule_checker('odm_2_0')) to list every problem.")
    if duplicates:
        raise OdmlibValidationError(
            f"Class {class_name!r} has more than one SubClass named "
            f"{', '.join(repr(d) for d in duplicates)}, so ParentClass is ambiguous",
            element_type="Class", hint=hint)
    links = parent_links(klass)
    for name, parent in links.items():
        if parent != class_name and parent not in links:
            raise OdmlibValidationError(
                f"SubClass {name!r} has ParentClass {parent!r}, which is neither the "
                f"Class ({class_name!r}) nor another of its SubClasses",
                element_type="SubClass", attribute="ParentClass", hint=hint)
    cycles = find_cycles(klass)
    if cycles:
        raise OdmlibValidationError(
            "SubClass ParentClass links form a cycle: "
            + " -> ".join(repr(n) for n in cycles[0]),
            element_type="Class", hint=hint)
    return links


def subclass_tree(klass: Any) -> Dict[Any, Any]:
    """The hierarchy as nested dicts of names, children in document order.

    ::

        {"BASIC DATA STRUCTURE": {
            "TIME-TO-EVENT": {"MEDICAL DEVICE TIME-TO-EVENT": {}},
        }}

    Raises:
        OdmlibValidationError: Two SubClasses share a name, a ``ParentClass`` names
            neither the Class nor a SubClass, or the links form a cycle.
    """
    links = _checked_links(klass)
    class_name = _name(klass)
    children: Dict[Any, List[Any]] = {class_name: []}
    for name in links:
        children.setdefault(name, [])
    for name, parent in links.items():
        children[parent].append(name)

    def build(node: Any) -> Dict[Any, Any]:
        return {child: build(child) for child in children[node]}

    return {class_name: build(class_name)}


def parent_chain(subclass: Any, klass: Any) -> List[Any]:
    """The names from *subclass* up to its Class: ``[subclass, parent, ..., Class]``.

    Args:
        subclass: A SubClass of *klass*. A SubClass holds no reference to its
            parent element, so the Class is passed in.
        klass: The Class that contains *subclass*.

    Raises:
        OdmlibValidationError: *subclass* is not one of *klass*'s SubClasses, or the
            hierarchy is inconsistent (see :func:`subclass_tree`).
    """
    if not any(sub is subclass for sub in _subclasses(klass)):
        raise OdmlibValidationError(
            f"SubClass {_name(subclass)!r} is not a SubClass of Class {_name(klass)!r}",
            element_type="SubClass")
    links = _checked_links(klass)
    class_name = _name(klass)
    chain = [_name(subclass)]
    while chain[-1] != class_name:
        chain.append(links[chain[-1]])
    return chain
