# -*-coding:utf-8 -*-
from processor.query_process.base import BaseNode


class ItemNameConfirmedNode(BaseNode):
    name = "item_name_confirmed_node"

    def process(self, state):

        return state