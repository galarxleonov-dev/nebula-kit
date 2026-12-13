"""Network architectures for the upscalers. Layer names match the published weight files exactly,
so the checkpoints load with strict=True (a mismatch fails loudly instead of producing garbage)."""
import torch
import torch.nn as nn
import torch.nn.functional as F


# ---------------------------------------------------------------- Real-ESRGAN x4plus (RRDBNet)
class _RDB(nn.Module):
    def __init__(self, nf=64, gc=32):
        super().__init__()
        self.conv1 = nn.Conv2d(nf, gc, 3, 1, 1)
        self.conv2 = nn.Conv2d(nf + gc, gc, 3, 1, 1)
        self.conv3 = nn.Conv2d(nf + 2 * gc, gc, 3, 1, 1)
        self.conv4 = nn.Conv2d(nf + 3 * gc, gc, 3, 1, 1)
        self.conv5 = nn.Conv2d(nf + 4 * gc, nf, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        x1 = self.lrelu(self.conv1(x))
        x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
        x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
        x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
        x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
        return x5 * 0.2 + x


class _RRDB(nn.Module):
    def __init__(self, nf, gc=32):
        super().__init__()
        self.rdb1, self.rdb2, self.rdb3 = _RDB(nf, gc), _RDB(nf, gc), _RDB(nf, gc)

    def forward(self, x):
        return self.rdb3(self.rdb2(self.rdb1(x))) * 0.2 + x


class RRDBNet(nn.Module):
    scale = 4

    def __init__(self, num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32):
        super().__init__()
        self.conv_first = nn.Conv2d(num_in_ch, num_feat, 3, 1, 1)
        self.body = nn.Sequential(*[_RRDB(num_feat, num_grow_ch) for _ in range(num_block)])
        self.conv_body = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_up1 = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_up2 = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_hr = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_last = nn.Conv2d(num_feat, num_out_ch, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        feat = self.conv_first(x)
        feat = feat + self.conv_body(self.body(feat))
        feat = self.lrelu(self.conv_up1(F.interpolate(feat, scale_factor=2, mode="nearest")))
        feat = self.lrelu(self.conv_up2(F.interpolate(feat, scale_factor=2, mode="nearest")))
        return self.conv_last(self.lrelu(self.conv_hr(feat)))


# ---------------------------------------------------------------- Real-CUGAN 4x (UpCunet v3)
class _SE(nn.Module):
    def __init__(self, ch, reduction=8):
        super().__init__()
        self.conv1 = nn.Conv2d(ch, ch // reduction, 1, 1, 0)
        self.conv2 = nn.Conv2d(ch // reduction, ch, 1, 1, 0)

    def forward(self, x):
        w = torch.sigmoid(self.conv2(F.relu(self.conv1(x.mean(dim=(2, 3), keepdim=True)), inplace=True)))
        return x * w


class _UNetConv(nn.Module):
    def __init__(self, cin, cmid, cout, se):
        super().__init__()
        self.conv = nn.Sequential(nn.Conv2d(cin, cmid, 3, 1, 0), nn.LeakyReLU(0.1, inplace=True),
                                  nn.Conv2d(cmid, cout, 3, 1, 0), nn.LeakyReLU(0.1, inplace=True))
        self.seblock = _SE(cout, 8) if se else None

    def forward(self, x):
        z = self.conv(x)
        return self.seblock(z) if self.seblock is not None else z


class _UNet1(nn.Module):
    def __init__(self, cin, cout):
        super().__init__()
        self.conv1 = _UNetConv(cin, 32, 64, se=False)
        self.conv1_down = nn.Conv2d(64, 64, 2, 2, 0)
        self.conv2 = _UNetConv(64, 128, 64, se=True)
        self.conv2_up = nn.ConvTranspose2d(64, 64, 2, 2, 0)
        self.conv3 = nn.Conv2d(64, 64, 3, 1, 0)
        self.conv_bottom = nn.ConvTranspose2d(64, cout, 4, 2, 3)

    def forward(self, x):
        x1 = self.conv1(x)
        x2 = F.leaky_relu(self.conv1_down(x1), 0.1, inplace=True)
        x2 = F.leaky_relu(self.conv2_up(self.conv2(x2)), 0.1, inplace=True)
        x1 = F.pad(x1, (-4, -4, -4, -4))
        x3 = F.leaky_relu(self.conv3(x1 + x2), 0.1, inplace=True)
        return self.conv_bottom(x3)


class _UNet2(nn.Module):
    def __init__(self, cin, cout):
        super().__init__()
        self.conv1 = _UNetConv(cin, 32, 64, se=False)
        self.conv1_down = nn.Conv2d(64, 64, 2, 2, 0)
        self.conv2 = _UNetConv(64, 64, 128, se=True)
        self.conv2_down = nn.Conv2d(128, 128, 2, 2, 0)
        self.conv3 = _UNetConv(128, 256, 128, se=True)
        self.conv3_up = nn.ConvTranspose2d(128, 128, 2, 2, 0)
        self.conv4 = _UNetConv(128, 64, 64, se=True)
        self.conv4_up = nn.ConvTranspose2d(64, 64, 2, 2, 0)
        self.conv5 = nn.Conv2d(64, 64, 3, 1, 0)
        self.conv_bottom = nn.Conv2d(64, cout, 3, 1, 0)

    def forward(self, x):
        x1 = self.conv1(x)
        x2 = F.leaky_relu(self.conv1_down(x1), 0.1, inplace=True)
        x2 = self.conv2(x2)
        x3 = F.leaky_relu(self.conv2_down(x2), 0.1, inplace=True)
        x3 = F.leaky_relu(self.conv3_up(self.conv3(x3)), 0.1, inplace=True)
        x2 = F.pad(x2, (-4, -4, -4, -4))
        x4 = F.leaky_relu(self.conv4_up(self.conv4(x2 + x3)), 0.1, inplace=True)
        x1 = F.pad(x1, (-16, -16, -16, -16))
        x5 = F.leaky_relu(self.conv5(x1 + x4), 0.1, inplace=True)
        return self.conv_bottom(x5)


class UpCunet4x(nn.Module):
    scale = 4

    def __init__(self, cin=3, cout=3):
        super().__init__()
        self.unet1 = _UNet1(cin, 64)
        self.unet2 = _UNet2(64, 64)
        self.ps = nn.PixelShuffle(2)
        self.conv_final = nn.Conv2d(64, 12, 3, 1, 0)

    def forward(self, x):
        """x: float tensor in 0..1, shape [1, 3, H, W]. Returns [1, 3, 4H, 4W] in 0..1."""
        n, c, h0, w0 = x.shape
        base = x
        ph, pw = ((h0 - 1) // 2 + 1) * 2, ((w0 - 1) // 2 + 1) * 2
        x = F.pad(x, (19, 19 + pw - w0, 19, 19 + ph - h0), "reflect")
        x = self.unet1(x)
        x0 = self.unet2(x)
        x1 = F.pad(x, (-20, -20, -20, -20))
        x = self.conv_final(x0 + x1)
        x = self.ps(F.pad(x, (-1, -1, -1, -1)))
        if pw != w0 or ph != h0:
            x = x[:, :, :h0 * 4, :w0 * 4]
        return x + F.interpolate(base, scale_factor=4, mode="nearest")
