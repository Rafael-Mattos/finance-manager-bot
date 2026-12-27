from dj_rql.drf.paginations import RQLLimitOffsetPagination


class TransactionPagination(RQLLimitOffsetPagination):
    default_limit = 50
    max_limit = 200
