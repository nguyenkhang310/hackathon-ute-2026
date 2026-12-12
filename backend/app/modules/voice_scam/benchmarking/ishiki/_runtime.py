"""Pure tensor subset of Ishiki Deepfake 0.5 Compact.

Source: https://huggingface.co/ishiki-labs/ishiki-deepfake-0.5
Revision: e318dc00cb9f4595dc688e54b1d276eee927bc79
License: MIT, as declared by the upstream model card.

Source SHA-256 references:
inference.py: bc0d8e0ea6c9f3718dc7132b112724b5ef6cfe4945e0ca5c1a62d0bfdb9e1bfa
runtime/compressed_modules.py: 9627a49b201e7c55d76fbecfa69e92044d529c275c61825d4712ecff32b470a0
runtime/ssl_model.py: 08b2b99b9cc0e90732746471325185f2eb144795ee35338e0a02951015a856c6
runtime/eval_full_dataset.py: b33a8cc9994b2511981630d620c0fc3bf1cb928be12a3a743acac59516efdb99
runtime/eval_full_v10.py: 8a7765974933385c8de3a2eb0f1c588aa89e684e27413c587ee4f1d24748c0fe

Adapted for Compact only, with direct tensor input and no upstream loader.
The graph backend derives from TakHemlata/SSL_Anti-spoofing.
Copyright (c) 2022 Hemlata

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

import torch
from torch import nn
from torch.nn import functional as F

TAP_LAYERS = (0, 2, 5, 8, 10, 12, 14, 16, 18, 20, 22, 24)


class TuckerPosConv1d(nn.Module):
    """16-group temporal convolution with a Tucker core and temporal basis."""

    def __init__(self, core, U_time, bias):
        super().__init__()
        self.core = nn.Parameter(core)  # (1024, 64, r_t)
        self.U_time = nn.Parameter(U_time)  # (16, 128, r_t)
        self.bias = nn.Parameter(bias)  # (1024,)

    def forward(self, x):
        # x: (B, 1024, T)
        W = torch.einsum("gik,gjk->gij", self.core.view(16, 64 * 64, -1), self.U_time).reshape(
            1024, 64, 128
        )
        out = F.conv1d(x, W.type_as(x), self.bias.type_as(x), padding=64, groups=16)[:, :, :-1]
        return F.gelu(out)


class CompressedTransformerLayer(nn.Module):
    def __init__(
        self,
        ln1_w,
        ln1_b,
        H_keep,
        qk_factors,
        v_factors,
        o_factors,
        ln2_w,
        ln2_b,
        ffn_mode,
        ffn_factors,
    ):
        super().__init__()
        self.H_keep = H_keep
        self.D_h = H_keep * 64
        self.ln1_w = nn.Parameter(ln1_w)
        self.ln1_b = nn.Parameter(ln1_b)

        if len(qk_factors) == 2:
            self.qk_is_lr = False
            self.qk_W = nn.Parameter(qk_factors[0])
            self.qk_b = nn.Parameter(qk_factors[1])
        else:
            self.qk_is_lr = True
            self.qk_U = nn.Parameter(qk_factors[0])
            self.qk_V = nn.Parameter(qk_factors[1])
            self.qk_b = nn.Parameter(qk_factors[2])

        if len(v_factors) == 2:
            self.v_is_lr = False
            self.v_W = nn.Parameter(v_factors[0])
            self.v_b = nn.Parameter(v_factors[1])
        else:
            self.v_is_lr = True
            self.v_U = nn.Parameter(v_factors[0])
            self.v_V = nn.Parameter(v_factors[1])
            self.v_b = nn.Parameter(v_factors[2])

        if len(o_factors) == 2:
            self.o_is_lr = False
            self.o_W = nn.Parameter(o_factors[0])
            self.o_b = nn.Parameter(o_factors[1])
        else:
            self.o_is_lr = True
            self.o_U = nn.Parameter(o_factors[0])
            self.o_V = nn.Parameter(o_factors[1])
            self.o_b = nn.Parameter(o_factors[2])

        self.ln2_w = nn.Parameter(ln2_w)
        self.ln2_b = nn.Parameter(ln2_b)
        self.ffn_mode = ffn_mode
        if ffn_mode == "full":
            self.fc1_W = nn.Parameter(ffn_factors[0])
            self.fc1_b = nn.Parameter(ffn_factors[1])
            self.fc2_W = nn.Parameter(ffn_factors[2])
            self.fc2_b = nn.Parameter(ffn_factors[3])
        elif ffn_mode == "lin":
            self.lin_U = nn.Parameter(ffn_factors[0])
            self.lin_V = nn.Parameter(ffn_factors[1])
            self.lin_b = nn.Parameter(ffn_factors[2])
        elif ffn_mode == "topk_res":
            self.fc1_W = nn.Parameter(ffn_factors[0])
            self.fc1_b = nn.Parameter(ffn_factors[1])
            self.fc2_W = nn.Parameter(ffn_factors[2])
            self.res_U = nn.Parameter(ffn_factors[3])
            self.res_V = nn.Parameter(ffn_factors[4])
            self.comb_b = nn.Parameter(ffn_factors[5])

    def forward(self, x):
        B, T, _ = x.shape
        ln1 = F.layer_norm(x.float(), (1024,), self.ln1_w.float(), self.ln1_b.float()).type_as(x)
        if self.qk_is_lr:
            qk = F.linear(
                F.linear(ln1, self.qk_V.type_as(x)), self.qk_U.type_as(x), self.qk_b.type_as(x)
            )
        else:
            qk = F.linear(ln1, self.qk_W.type_as(x), self.qk_b.type_as(x))
        q, k = qk[:, :, : self.D_h], qk[:, :, self.D_h :]

        if self.v_is_lr:
            v = F.linear(
                F.linear(ln1, self.v_V.type_as(x)), self.v_U.type_as(x), self.v_b.type_as(x)
            )
        else:
            v = F.linear(ln1, self.v_W.type_as(x), self.v_b.type_as(x))

        q = q.view(B, T, self.H_keep, 64).transpose(1, 2)
        k = k.view(B, T, self.H_keep, 64).transpose(1, 2)
        v = v.view(B, T, self.H_keep, 64).transpose(1, 2)
        at = F.scaled_dot_product_attention(q, k, v).transpose(1, 2).reshape(B, T, self.D_h)

        if self.o_is_lr:
            attn_out = F.linear(
                F.linear(at, self.o_V.type_as(x)), self.o_U.type_as(x), self.o_b.type_as(x)
            )
        else:
            attn_out = F.linear(at, self.o_W.type_as(x), self.o_b.type_as(x))
        xmid = x + attn_out

        ln2 = F.layer_norm(xmid.float(), (1024,), self.ln2_w.float(), self.ln2_b.float()).type_as(
            xmid
        )
        if self.ffn_mode == "full":
            ffn_out = F.linear(
                F.gelu(F.linear(ln2, self.fc1_W.type_as(xmid), self.fc1_b.type_as(xmid))),
                self.fc2_W.type_as(xmid),
                self.fc2_b.type_as(xmid),
            )
        elif self.ffn_mode == "lin":
            ffn_out = F.linear(
                F.linear(ln2, self.lin_V.type_as(xmid)),
                self.lin_U.type_as(xmid),
                self.lin_b.type_as(xmid),
            )
        elif self.ffn_mode == "topk_res":
            h = F.gelu(F.linear(ln2, self.fc1_W.type_as(xmid), self.fc1_b.type_as(xmid)))
            ffn_out = F.linear(h, self.fc2_W.type_as(xmid)) + F.linear(
                F.linear(ln2, self.res_V.type_as(xmid)),
                self.res_U.type_as(xmid),
                self.comb_b.type_as(xmid),
            )
        return xmid + ffn_out


class Rank64Bridge(nn.Module):
    def __init__(self, U, V, b):
        super().__init__()
        self.U = nn.Parameter(U)
        self.V = nn.Parameter(V)
        self.b = nn.Parameter(b)

    def forward(self, x):
        ln = F.layer_norm(x.float(), (1024,)).type_as(x)
        return x + F.linear(F.linear(ln, self.V.type_as(x)), self.U.type_as(x), self.b.type_as(x))


class TransposeLast(nn.Module):
    def forward(self, x):
        return x.transpose(-2, -1)


class CompactBackbone(nn.Module):
    def __init__(self):
        super().__init__()
        cfg = [(512, 10, 5)] + [(512, 3, 2)] * 4 + [(512, 2, 2)] * 2
        blocks = []
        in_d = 1
        for out_d, k, s in cfg:
            blocks.append(
                nn.Sequential(
                    nn.Conv1d(in_d, out_d, k, stride=s, bias=True),
                    nn.Dropout(0.0),
                    nn.Sequential(
                        TransposeLast(),
                        nn.LayerNorm(out_d, elementwise_affine=True),
                        TransposeLast(),
                    ),
                    nn.GELU(),
                )
            )
            in_d = out_d
        self.feature_extractor = nn.Module()
        self.feature_extractor.conv_layers = nn.ModuleList(blocks)
        self.layer_norm = nn.LayerNorm(512)
        self.post_extract_proj = nn.Linear(512, 1024)
        self.encoder = nn.Module()
        self.encoder.layer_norm = nn.LayerNorm(1024)


class GraphAttentionLayer(nn.Module):
    def __init__(self, in_dim, out_dim, **kwargs):
        super().__init__()

        # attention map
        self.att_proj = nn.Linear(in_dim, out_dim)
        self.att_weight = self._init_new_params(out_dim, 1)

        # project
        self.proj_with_att = nn.Linear(in_dim, out_dim)
        self.proj_without_att = nn.Linear(in_dim, out_dim)

        # batch norm
        self.bn = nn.BatchNorm1d(out_dim)

        # dropout for inputs
        self.input_drop = nn.Dropout(p=0.2)

        # activate
        self.act = nn.SELU(inplace=True)

        # temperature
        self.temp = 1.0
        if "temperature" in kwargs:
            self.temp = kwargs["temperature"]

    def forward(self, x):
        """
        x   :(#bs, #node, #dim)
        """
        # apply input dropout
        x = self.input_drop(x)

        # derive attention map
        att_map = self._derive_att_map(x)

        # projection
        x = self._project(x, att_map)

        # apply batch norm
        x = self._apply_BN(x)
        x = self.act(x)
        return x

    def _pairwise_mul_nodes(self, x):
        """
        Calculates pairwise multiplication of nodes.
        - for attention map
        x           :(#bs, #node, #dim)
        out_shape   :(#bs, #node, #node, #dim)
        """

        nb_nodes = x.size(1)
        x = x.unsqueeze(2).expand(-1, -1, nb_nodes, -1)
        x_mirror = x.transpose(1, 2)

        return x * x_mirror

    def _derive_att_map(self, x):
        """
        x           :(#bs, #node, #dim)
        out_shape   :(#bs, #node, #node, 1)
        """
        att_map = self._pairwise_mul_nodes(x)
        # size: (#bs, #node, #node, #dim_out)
        att_map = torch.tanh(self.att_proj(att_map))
        # size: (#bs, #node, #node, 1)
        att_map = torch.matmul(att_map, self.att_weight)

        # apply temperature
        att_map = att_map / self.temp

        att_map = F.softmax(att_map, dim=-2)

        return att_map

    def _project(self, x, att_map):
        x1 = self.proj_with_att(torch.matmul(att_map.squeeze(-1), x))
        x2 = self.proj_without_att(x)

        return x1 + x2

    def _apply_BN(self, x):
        org_size = x.size()
        x = x.view(-1, org_size[-1])
        x = self.bn(x)
        x = x.view(org_size)

        return x

    def _init_new_params(self, *size):
        out = nn.Parameter(torch.FloatTensor(*size))
        nn.init.xavier_normal_(out)
        return out


class HtrgGraphAttentionLayer(nn.Module):
    def __init__(self, in_dim, out_dim, **kwargs):
        super().__init__()

        self.proj_type1 = nn.Linear(in_dim, in_dim)
        self.proj_type2 = nn.Linear(in_dim, in_dim)

        # attention map
        self.att_proj = nn.Linear(in_dim, out_dim)
        self.att_projM = nn.Linear(in_dim, out_dim)

        self.att_weight11 = self._init_new_params(out_dim, 1)
        self.att_weight22 = self._init_new_params(out_dim, 1)
        self.att_weight12 = self._init_new_params(out_dim, 1)
        self.att_weightM = self._init_new_params(out_dim, 1)

        # project
        self.proj_with_att = nn.Linear(in_dim, out_dim)
        self.proj_without_att = nn.Linear(in_dim, out_dim)

        self.proj_with_attM = nn.Linear(in_dim, out_dim)
        self.proj_without_attM = nn.Linear(in_dim, out_dim)

        # batch norm
        self.bn = nn.BatchNorm1d(out_dim)

        # dropout for inputs
        self.input_drop = nn.Dropout(p=0.2)

        # activate
        self.act = nn.SELU(inplace=True)

        # temperature
        self.temp = 1.0
        if "temperature" in kwargs:
            self.temp = kwargs["temperature"]

    def forward(self, x1, x2, master=None):
        """
        x1  :(#bs, #node, #dim)
        x2  :(#bs, #node, #dim)
        """
        num_type1 = x1.size(1)
        num_type2 = x2.size(1)
        x1 = self.proj_type1(x1)
        x2 = self.proj_type2(x2)
        x = torch.cat([x1, x2], dim=1)

        if master is None:
            master = torch.mean(x, dim=1, keepdim=True)
        # apply input dropout
        x = self.input_drop(x)

        # derive attention map
        att_map = self._derive_att_map(x, num_type1, num_type2)
        # directional edge for master node
        master = self._update_master(x, master)
        # projection
        x = self._project(x, att_map)
        # apply batch norm
        x = self._apply_BN(x)
        x = self.act(x)

        x1 = x.narrow(1, 0, num_type1)
        x2 = x.narrow(1, num_type1, num_type2)
        return x1, x2, master

    def _update_master(self, x, master):

        att_map = self._derive_att_map_master(x, master)
        master = self._project_master(x, master, att_map)

        return master

    def _pairwise_mul_nodes(self, x):
        """
        Calculates pairwise multiplication of nodes.
        - for attention map
        x           :(#bs, #node, #dim)
        out_shape   :(#bs, #node, #node, #dim)
        """

        nb_nodes = x.size(1)
        x = x.unsqueeze(2).expand(-1, -1, nb_nodes, -1)
        x_mirror = x.transpose(1, 2)

        return x * x_mirror

    def _derive_att_map_master(self, x, master):
        """
        x           :(#bs, #node, #dim)
        out_shape   :(#bs, #node, #node, 1)
        """
        att_map = x * master
        att_map = torch.tanh(self.att_projM(att_map))

        att_map = torch.matmul(att_map, self.att_weightM)

        # apply temperature
        att_map = att_map / self.temp

        att_map = F.softmax(att_map, dim=-2)

        return att_map

    def _derive_att_map(self, x, num_type1, num_type2):
        """
        x           :(#bs, #node, #dim)
        out_shape   :(#bs, #node, #node, 1)
        """
        att_map = self._pairwise_mul_nodes(x)
        # size: (#bs, #node, #node, #dim_out)
        att_map = torch.tanh(self.att_proj(att_map))
        # size: (#bs, #node, #node, 1)

        att_board = torch.zeros_like(att_map[:, :, :, 0]).unsqueeze(-1)

        att_board[:, :num_type1, :num_type1, :] = torch.matmul(
            att_map[:, :num_type1, :num_type1, :], self.att_weight11
        )
        att_board[:, num_type1:, num_type1:, :] = torch.matmul(
            att_map[:, num_type1:, num_type1:, :], self.att_weight22
        )
        att_board[:, :num_type1, num_type1:, :] = torch.matmul(
            att_map[:, :num_type1, num_type1:, :], self.att_weight12
        )
        att_board[:, num_type1:, :num_type1, :] = torch.matmul(
            att_map[:, num_type1:, :num_type1, :], self.att_weight12
        )

        att_map = att_board

        # apply temperature
        att_map = att_map / self.temp

        att_map = F.softmax(att_map, dim=-2)

        return att_map

    def _project(self, x, att_map):
        x1 = self.proj_with_att(torch.matmul(att_map.squeeze(-1), x))
        x2 = self.proj_without_att(x)

        return x1 + x2

    def _project_master(self, x, master, att_map):

        x1 = self.proj_with_attM(torch.matmul(att_map.squeeze(-1).unsqueeze(1), x))
        x2 = self.proj_without_attM(master)

        return x1 + x2

    def _apply_BN(self, x):
        org_size = x.size()
        x = x.view(-1, org_size[-1])
        x = self.bn(x)
        x = x.view(org_size)

        return x

    def _init_new_params(self, *size):
        out = nn.Parameter(torch.FloatTensor(*size))
        nn.init.xavier_normal_(out)
        return out


class GraphPool(nn.Module):
    def __init__(self, k: float, in_dim: int, p: float | int):
        super().__init__()
        self.k = k
        self.sigmoid = nn.Sigmoid()
        self.proj = nn.Linear(in_dim, 1)
        self.drop = nn.Dropout(p=p) if p > 0 else nn.Identity()
        self.in_dim = in_dim

    def forward(self, h):
        Z = self.drop(h)
        weights = self.proj(Z)
        scores = self.sigmoid(weights)
        new_h = self.top_k_graph(scores, h, self.k)

        return new_h

    def top_k_graph(self, scores, h, k):
        """
        args
        =====
        scores: attention-based weights (#bs, #node, 1)
        h: graph data (#bs, #node, #dim)
        k: ratio of remaining nodes, (float)
        returns
        =====
        h: graph pool applied data (#bs, #node', #dim)
        """
        _, n_nodes, n_feat = h.size()
        n_nodes = max(int(n_nodes * k), 1)
        _, idx = torch.topk(scores, n_nodes, dim=1)
        idx = idx.expand(-1, -1, n_feat)

        h = h * scores
        h = torch.gather(h, 1, idx)

        return h


class Residual_block(nn.Module):
    def __init__(self, nb_filts, first=False):
        super().__init__()
        self.first = first

        if not self.first:
            self.bn1 = nn.BatchNorm2d(num_features=nb_filts[0])
        self.conv1 = nn.Conv2d(
            in_channels=nb_filts[0],
            out_channels=nb_filts[1],
            kernel_size=(2, 3),
            padding=(1, 1),
            stride=1,
        )
        self.selu = nn.SELU(inplace=True)

        self.bn2 = nn.BatchNorm2d(num_features=nb_filts[1])
        self.conv2 = nn.Conv2d(
            in_channels=nb_filts[1],
            out_channels=nb_filts[1],
            kernel_size=(2, 3),
            padding=(0, 1),
            stride=1,
        )

        if nb_filts[0] != nb_filts[1]:
            self.downsample = True
            self.conv_downsample = nn.Conv2d(
                in_channels=nb_filts[0],
                out_channels=nb_filts[1],
                padding=(0, 1),
                kernel_size=(1, 3),
                stride=1,
            )

        else:
            self.downsample = False

    def forward(self, x):
        identity = x
        if not self.first:
            out = self.bn1(x)
            out = self.selu(out)
        else:
            out = x

        out = self.conv1(x)

        out = self.bn2(out)
        out = self.selu(out)
        out = self.conv2(out)

        if self.downsample:
            identity = self.conv_downsample(identity)

        out += identity
        return out


class AasistHead(nn.Module):
    def __init__(self):
        super().__init__()

        # AASIST parameters
        filts = [128, [1, 32], [32, 32], [32, 64], [64, 64]]
        gat_dims = [64, 32]
        pool_ratios = [0.5, 0.5, 0.5, 0.5]
        temperatures = [2.0, 2.0, 100.0, 100.0]

        self.LL = nn.Linear(1024, 128)

        self.first_bn = nn.BatchNorm2d(num_features=1)
        self.first_bn1 = nn.BatchNorm2d(num_features=64)
        self.drop = nn.Dropout(0.5, inplace=True)
        self.drop_way = nn.Dropout(0.2, inplace=True)
        self.selu = nn.SELU(inplace=True)

        # RawNet2 encoder
        self.encoder = nn.Sequential(
            nn.Sequential(Residual_block(nb_filts=filts[1], first=True)),
            nn.Sequential(Residual_block(nb_filts=filts[2])),
            nn.Sequential(Residual_block(nb_filts=filts[3])),
            nn.Sequential(Residual_block(nb_filts=filts[4])),
            nn.Sequential(Residual_block(nb_filts=filts[4])),
            nn.Sequential(Residual_block(nb_filts=filts[4])),
        )

        self.attention = nn.Sequential(
            nn.Conv2d(64, 128, kernel_size=(1, 1)),
            nn.SELU(inplace=True),
            nn.BatchNorm2d(128),
            nn.Conv2d(128, 64, kernel_size=(1, 1)),
        )
        # position encoding
        self.pos_S = nn.Parameter(torch.randn(1, 42, filts[-1][-1]))

        self.master1 = nn.Parameter(torch.randn(1, 1, gat_dims[0]))
        self.master2 = nn.Parameter(torch.randn(1, 1, gat_dims[0]))

        # Graph module
        self.GAT_layer_S = GraphAttentionLayer(
            filts[-1][-1], gat_dims[0], temperature=temperatures[0]
        )
        self.GAT_layer_T = GraphAttentionLayer(
            filts[-1][-1], gat_dims[0], temperature=temperatures[1]
        )
        # HS-GAL layer
        self.HtrgGAT_layer_ST11 = HtrgGraphAttentionLayer(
            gat_dims[0], gat_dims[1], temperature=temperatures[2]
        )
        self.HtrgGAT_layer_ST12 = HtrgGraphAttentionLayer(
            gat_dims[1], gat_dims[1], temperature=temperatures[2]
        )
        self.HtrgGAT_layer_ST21 = HtrgGraphAttentionLayer(
            gat_dims[0], gat_dims[1], temperature=temperatures[2]
        )
        self.HtrgGAT_layer_ST22 = HtrgGraphAttentionLayer(
            gat_dims[1], gat_dims[1], temperature=temperatures[2]
        )

        # Graph pooling layers
        self.pool_S = GraphPool(pool_ratios[0], gat_dims[0], 0.3)
        self.pool_T = GraphPool(pool_ratios[1], gat_dims[0], 0.3)
        self.pool_hS1 = GraphPool(pool_ratios[2], gat_dims[1], 0.3)
        self.pool_hT1 = GraphPool(pool_ratios[2], gat_dims[1], 0.3)

        self.pool_hS2 = GraphPool(pool_ratios[2], gat_dims[1], 0.3)
        self.pool_hT2 = GraphPool(pool_ratios[2], gat_dims[1], 0.3)

        self.out_layer = nn.Linear(5 * gat_dims[1], 2)


def run_aasist_from_ssl(model, ssl_feat):
    x = model.LL(ssl_feat)
    x = x.transpose(1, 2).unsqueeze(dim=1)
    x = F.max_pool2d(x, (3, 3))
    x = model.first_bn(x)
    x = model.selu(x)
    x = model.encoder(x)
    x = model.first_bn1(x)
    x = model.selu(x)
    w = model.attention(x)
    w1 = F.softmax(w, dim=-1)
    m_s = torch.sum(x * w1, dim=-1)
    e_S = m_s.transpose(1, 2) + model.pos_S
    gat_S = model.GAT_layer_S(e_S)
    out_S = model.pool_S(gat_S)
    w2 = F.softmax(w, dim=-2)
    m1 = torch.sum(x * w2, dim=-2)
    e_T = m1.transpose(1, 2)
    gat_T = model.GAT_layer_T(e_T)
    out_T = model.pool_T(gat_T)
    out_T1, out_S1, master1 = model.HtrgGAT_layer_ST11(out_T, out_S, master=model.master1)
    out_S1 = model.pool_hS1(out_S1)
    out_T1 = model.pool_hT1(out_T1)
    out_T_aug, out_S_aug, master_aug = model.HtrgGAT_layer_ST12(out_T1, out_S1, master=master1)
    out_T1 = out_T1 + out_T_aug
    out_S1 = out_S1 + out_S_aug
    master1 = master1 + master_aug
    out_T2, out_S2, master2 = model.HtrgGAT_layer_ST21(out_T, out_S, master=model.master2)
    out_S2 = model.pool_hS2(out_S2)
    out_T2 = model.pool_hT2(out_T2)
    out_T_aug, out_S_aug, master_aug = model.HtrgGAT_layer_ST22(out_T2, out_S2, master=master2)
    out_T2 = out_T2 + out_T_aug
    out_S2 = out_S2 + out_S_aug
    master2 = master2 + master_aug
    out_T = torch.max(out_T1, out_T2)
    out_S = torch.max(out_S1, out_S2)
    master = torch.max(master1, master2)
    T_max, _ = torch.max(torch.abs(out_T), dim=1)
    T_avg = torch.mean(out_T, dim=1)
    S_max, _ = torch.max(torch.abs(out_S), dim=1)
    S_avg = torch.mean(out_S, dim=1)
    last_hidden = torch.cat([T_max, T_avg, S_max, S_avg, master.squeeze(1)], dim=1)
    logits = model.out_layer(last_hidden)
    return logits, last_hidden


def compute_c_stft_gpu(wav_batch, win):
    rms = torch.sqrt(torch.mean(wav_batch**2, dim=-1, keepdim=True) + 1e-8)
    w = wav_batch / rms
    spec = torch.stft(
        w, n_fft=512, hop_length=160, win_length=400, window=win, center=False, return_complex=True
    )[:, 1:257, :400]
    mag = torch.abs(spec)
    log_mag = torch.log(mag.view(w.size(0), 64, 4, 400).mean(dim=2) + 1e-5)
    log_mag = (log_mag - log_mag.mean(dim=(-2, -1), keepdim=True)) / (
        log_mag.std(dim=(-2, -1), keepdim=True) + 1e-5
    )
    return torch.cat([log_mag.mean(dim=-1), log_mag.std(dim=-1)], dim=1)


def compute_spectra_stft_gpu(b, win400, win160):
    b_pre = torch.cat([b[:, :1], b[:, 1:] - 0.97 * b[:, :-1]], dim=1)
    S1 = torch.stft(
        b_pre, n_fft=512, hop_length=160, win_length=400, window=win400, return_complex=True
    ).abs()
    S1_log = torch.log(S1[:, :256, :] + 1e-5).view(b.size(0), 64, 4, -1).mean(dim=2)
    S1_fcmvn = S1_log - S1_log.mean(dim=1, keepdim=True)
    dS1 = S1_fcmvn[:, :, 1:] - S1_fcmvn[:, :, :-1]
    S2 = torch.stft(
        b_pre, n_fft=256, hop_length=80, win_length=160, window=win160, return_complex=True
    ).abs()
    S2_log = torch.log(S2[:, :128, :] + 1e-5).view(b.size(0), 32, 4, -1).mean(dim=2)
    S2_fcmvn = S2_log - S2_log.mean(dim=1, keepdim=True)
    dS2 = S2_fcmvn[:, :, 1:] - S2_fcmvn[:, :, :-1]
    return torch.cat(
        [
            S1_fcmvn.mean(dim=-1),
            S1_fcmvn.std(dim=-1),
            torch.log(dS1.std(dim=-1) + 1e-4),
            S2_fcmvn.std(dim=-1),
            torch.log(dS2.std(dim=-1) + 1e-4),
        ],
        dim=1,
    ).clamp(-20.0, 20.0)


def compute_components(b, w2v, pos_mod, comp_layers, bridge_mod, m, head, win400, win160):
    def hd(key):
        return head[key]

    def hdf(key):
        return head[key].reshape(())

    W_wb_10S, b_wb_10S, Wq_wb_10S, bq_wb_10S = (
        hd("W_wb_10S"),
        hdf("b_wb_10S"),
        hd("Wq_wb_10S"),
        hdf("bq_wb_10S"),
    )
    W_wb_wild_10S, b_wb_wild_10S, Wq_wb_wild_10S, bq_wb_wild_10S = (
        hd("W_wb_wild_10S"),
        hdf("b_wb_wild_10S"),
        hd("Wq_wb_wild_10S"),
        hdf("bq_wb_wild_10S"),
    )
    W_pstn_10S, b_pstn_10S, Wq_pstn_10S, bq_pstn_10S = (
        hd("W_pstn_10S"),
        hdf("b_pstn_10S"),
        hd("Wq_pstn_10S"),
        hdf("bq_pstn_10S"),
    )
    W_asv5_10S, b_asv5_10S, Wq_asv5_10S, bq_asv5_10S = (
        hd("W_asv5_10S"),
        hdf("b_asv5_10S"),
        hd("Wq_asv5_10S"),
        hdf("bq_asv5_10S"),
    )
    W_inv_10S, b_inv_10S = hd("W_inv_10S"), hdf("b_inv_10S")
    mu_quad_10S, oinv_quad_10S = hd("mu_quad_10S"), hd("oinv_quad_10S")
    w_spec_wb, b_spec_wb = hd("w_spec_wb"), hdf("b_spec_wb")
    w_spec_asv5, b_spec_asv5 = hd("w_spec_asv5"), hdf("b_spec_asv5")
    wq_spec544, bq_spec544, mu_h544, oinv_h544 = (
        hd("wq_spec544"),
        hdf("bq_spec544"),
        hd("mu_h544"),
        hd("oinv_h544"),
    )
    W_rout_asv5_7S, w_rout_asv5_stsp, b_rout_asv5 = (
        hd("W_rout_asv5_7S"),
        hd("w_rout_asv5_stsp"),
        hdf("b_rout_asv5"),
    )
    W_rout_wild_7S, w_rout_wild_stsp, b_rout_wild = (
        hd("W_rout_wild_7S"),
        hd("w_rout_wild_stsp"),
        hdf("b_rout_wild"),
    )

    B = b.size(0)
    out_wb_st = b.new_zeros(B) + b_wb_10S + bq_wb_10S
    out_wb_wi = b.new_zeros(B) + b_wb_wild_10S + bq_wb_wild_10S
    out_pstn_l = b.new_zeros(B) + b_pstn_10S
    out_pstn_q = b.new_zeros(B) + bq_pstn_10S
    out_asv5_l = b.new_zeros(B) + b_asv5_10S
    out_asv5_q = b.new_zeros(B) + bq_asv5_10S
    out_inv_l = b.new_zeros(B) + b_inv_10S
    out_rasv5 = b.new_zeros(B) + b_rout_asv5
    out_rwild = b.new_zeros(B) + b_rout_wild

    b = b / (b.abs().amax(dim=1, keepdim=True).clamp(min=0.15))
    stft_f = compute_c_stft_gpu(b, win400).float().clamp(-20.0, 20.0)
    spec_f = compute_spectra_stft_gpu(b, win400, win160).float().clamp(-20.0, 20.0)

    wav_frames = b[:, : 201 * 320].view(B, 201, 320)
    frame_e = torch.log(wav_frames.pow(2).mean(dim=-1) + 1e-8)
    z_e = (frame_e - frame_e.mean(dim=1, keepdim=True)) / (frame_e.std(dim=1, keepdim=True) + 1e-4)
    w_voiced = F.softmax(2.0 * z_e, dim=1).unsqueeze(-1)
    w_pause = F.softmax(-2.0 * z_e, dim=1).unsqueeze(-1)

    x = b.unsqueeze(1)
    for conv in w2v.feature_extractor.conv_layers:
        x = conv[0](x)
        x = (
            F.layer_norm(
                x.transpose(-2, -1).float(),
                (512,),
                conv[2][1].weight.float(),
                conv[2][1].bias.float(),
            )
            .transpose(-2, -1)
            .type_as(x)
        )
        x = F.gelu(x)
    x = x.transpose(1, 2)
    x = F.layer_norm(x.float(), (512,), w2v.layer_norm.weight.float(), w2v.layer_norm.bias.float())
    x = w2v.post_extract_proj(x)
    x = x + pos_mod(x.transpose(1, 2)).transpose(1, 2)
    cur = {0: F.layer_norm(x.float(), (1024,))}
    with torch.amp.autocast("cuda", dtype=torch.float16, enabled=b.is_cuda):
        for l_idx, layer in enumerate(comp_layers, start=1):
            x = layer(x)
            if l_idx in TAP_LAYERS:
                cur[l_idx] = F.layer_norm(x.float(), (1024,))
        x_br = bridge_mod(x)
        cur[24] = F.layer_norm(
            x_br.float(),
            (1024,),
            w2v.encoder.layer_norm.weight.float(),
            w2v.encoder.layer_norm.bias.float(),
        )
    stsp = torch.cat([stft_f, spec_f], dim=1)
    out_rasv5 += stsp @ w_rout_asv5_stsp
    out_rwild += stsp @ w_rout_wild_stsp
    for p_pos, l_idx in enumerate(TAP_LAYERS):
        st_l = cur[l_idx]
        mu = st_l.mean(dim=1)
        sd_t = st_l.std(dim=1) + 1e-4
        st_cmvn = (st_l - mu.unsqueeze(1)) / sd_t.unsqueeze(1)
        d1 = st_cmvn[:, 1:, :] - st_cmvn[:, :-1, :]
        d2 = d1[:, 1:, :] - d1[:, :-1, :]
        s2 = st_cmvn[:, 2:, :] - st_cmvn[:, :-2, :]
        s4 = st_cmvn[:, 4:, :] - st_cmvn[:, :-4, :]
        d1_norm = d1 / (d1.std(dim=1, keepdim=True) + 1e-4)
        vp_diff = (w_voiced * st_cmvn).sum(dim=1) - (w_pause * st_cmvn).sum(dim=1)
        top_d1 = torch.log(torch.topk(d1.pow(2), k=30, dim=1)[0].mean(dim=1).sqrt() + 1e-4)
        lag1_ch = (st_cmvn * torch.roll(st_cmvn, shifts=1, dims=-1)).mean(dim=1)
        d1_ch = (d1_norm * torch.roll(d1_norm, shifts=1, dims=-1)).mean(dim=1)
        log_s4 = torch.log(s4.std(dim=1) + 1e-4)
        f7_vec = torch.cat(
            [
                mu.clamp(-20, 20),
                torch.log(sd_t).clamp(-20, 20),
                torch.log(d1.std(1) + 1e-4).clamp(-20, 20),
                torch.log(d2.std(1) + 1e-4).clamp(-20, 20),
                torch.log(s2.std(1) + 1e-4).clamp(-20, 20),
                vp_diff.clamp(-20, 20),
                top_d1.clamp(-20, 20),
            ],
            dim=1,
        )
        f10_vec = torch.cat(
            [f7_vec, lag1_ch.clamp(-20, 20), d1_ch.clamp(-20, 20), log_s4.clamp(-20, 20)], dim=1
        )
        z_pos = F.relu((f10_vec - mu_quad_10S[p_pos]) * oinv_quad_10S[p_pos])
        zq = torch.log1p(z_pos * z_pos)

        out_rasv5 += f7_vec @ W_rout_asv5_7S[p_pos]
        out_rwild += f7_vec @ W_rout_wild_7S[p_pos]
        out_wb_st += (f10_vec @ W_wb_10S[p_pos]) + (zq @ Wq_wb_10S[p_pos])
        out_wb_wi += (f10_vec @ W_wb_wild_10S[p_pos]) + (zq @ Wq_wb_wild_10S[p_pos])
        out_pstn_l += f10_vec @ W_pstn_10S[p_pos]
        out_pstn_q += zq @ Wq_pstn_10S[p_pos]
        out_asv5_l += f10_vec @ W_asv5_10S[p_pos]
        out_asv5_q += zq @ Wq_asv5_10S[p_pos]
        out_inv_l += f10_vec @ W_inv_10S[p_pos]

    logits, hid = run_aasist_from_ssl(m, cur[24])
    out_ws1 = -logits[:, 1].float()
    hst = torch.cat([hid.float().clamp(-20.0, 20.0), stft_f, spec_f], dim=1)
    qhst = torch.log1p(F.relu((hst - mu_h544) * oinv_h544).pow(2))
    sq_544 = (qhst @ wq_spec544) + bq_spec544
    sh_wb_lin = (hst @ w_spec_wb) + b_spec_wb
    out_sh_ps = sh_wb_lin
    out_sh_wb = sh_wb_lin + 0.25 * sq_544
    out_sh_a5 = (hst @ w_spec_asv5) + b_spec_asv5 + 0.15 * sq_544
    out_diffe = stft_f[:, 33:62].mean(dim=1) - stft_f[:, 3:27].mean(dim=1)
    return torch.stack(
        [
            out_wb_st,
            out_wb_wi,
            out_pstn_l,
            out_pstn_q,
            out_asv5_l,
            out_asv5_q,
            out_inv_l,
            out_rasv5,
            out_rwild,
            out_ws1,
            out_sh_wb,
            out_sh_ps,
            out_sh_a5,
            out_diffe,
        ],
        dim=1,
    )


def route_scores(comps):
    (
        s_wb_st,
        s_wb_wi,
        s_pstn_l,
        s_pstn_q,
        s_asv5_l,
        s_asv5_q,
        s_inv_l,
        r_asv5,
        r_wild,
        w_s1,
        sh_wb,
        sh_ps,
        sh_asv5,
        diff_e,
    ) = comps.unbind(dim=1)
    bf_a5 = torch.sigmoid(2.0 * (4.50 - s_inv_l))
    s_asv5_l_casn = (
        0.20 * s_asv5_l + 0.80 * s_inv_l - 0.50 * bf_a5 * F.relu(s_asv5_l - s_inv_l - 0.50)
    )
    s_asv5_q_casn = (1.0 - 0.45 * bf_a5) * s_asv5_q
    bf_ps = torch.sigmoid(2.0 * (3.50 - s_inv_l))
    s_pstn_l_casn = (
        0.90 * s_pstn_l + 0.10 * s_inv_l - 0.35 * bf_ps * F.relu(s_pstn_l - s_inv_l - 0.50)
    )

    g_wild = torch.sigmoid(2.0 * (r_wild - 2.20))
    g_asv5 = torch.sigmoid(4.0 * (r_asv5 - 0.45))
    g_pstn = (1.0 - g_asv5) * torch.sigmoid(12.0 * (-1.52 - diff_e))
    g_wb = torch.clamp(1.0 - g_asv5 - g_pstn, min=0.0)

    sc_pstn_sota = (0.10 * w_s1 + 0.16 * sh_ps + s_pstn_l_casn + s_pstn_q) * 1.3467 - 1.9500
    sc_asv5_sota = (0.04 * w_s1 + 0.10 * sh_asv5 + s_asv5_l_casn + s_asv5_q_casn) * 1.3500 + 0.8000
    sc_wb_hyb = (1.0 - g_wild) * (
        (0.06 * w_s1 + 0.10 * sh_wb + 0.88 * s_wb_st) * 1.1905
    ) + g_wild * ((0.22 * w_s1 + 0.19 * sh_wb + 0.72 * s_wb_wi) * 1.3889)
    sc_p22h = g_wb * sc_wb_hyb + g_pstn * sc_pstn_sota + g_asv5 * sc_asv5_sota
    return sc_p22h
