function I_wav = generate_LP(period_list, x_list, amp_list, DoeParm_wave)
spl_list = cell(1,length(amp_list));
figure('Position',[100 100 300 400])
for kk = 1:length(amp_list)
    z = [];
    for ii=1:length(period_list)
        DoeParm_wave.xCellSize = x_list(ii);
        period = period_list(ii);
        x0 = 0:DoeParm_wave.pixelSize:DoeParm_wave.xCellSize;
        z_sep = zeros(1,round(DoeParm_wave.xSepSize/DoeParm_wave.pixelSize));

        % ===== 生成单个 block =====
        z_block = 0.5 - 0.5*cos(2*pi/period*x0);

        % ===== 关键：按本 block 实际离散最值归一化到 [0,255] =====
        zmin = min(z_block);
        zmax = max(z_block);
        if zmax - zmin > eps
            z_block = (z_block - zmin) / (zmax - zmin) * 255;
        else
            z_block = z_block * 0;   % 防止除零
        end
        % =======================================================

        if ii==1
            z = z_block;
        else
            z = [z, z_sep, z_block];
        end
    end

    z0 = 127.5;                         % 明确指定 DC 中心，不要再用 (max-min)/2
    z2 = z0 + (z - z0) * amp_list(kk);

    DoeParm_wave.xCellSize = length(z2)*DoeParm_wave.pixelSize;
    I2 = Stitch2D(z2, DoeParm_wave);
    spl_list{kk} = I2;
    subplot(length(amp_list),1,kk)
    plot(z,'.-'); hold on; plot(z2,'.-')
    ylim([0 255])
end

DoeParm_wave.xSepSize = 100;
I_wav = MergeCells(2, DoeParm_wave.xSepSize, DoeParm_wave.ySepSize, ...
                   DoeParm_wave.markerWidth, DoeParm_wave.pixelSize, spl_list);
I_wav = uint8(I_wav);