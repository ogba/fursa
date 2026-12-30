"""The web addresses that the screens call. Each file has one topic: tenders, runs, company, system.

These functions are short on purpose: they check the request, call another folder, and return JSON.
FastAPI turns the JSON of a request into the classes that end with "Request", and refuses wrong input.

An HTTPException becomes an error answer. The numbers have a fixed meaning:

    404   we can't find it              413   the file is too big
    409   not possible at this moment   422   the input is wrong
"""
