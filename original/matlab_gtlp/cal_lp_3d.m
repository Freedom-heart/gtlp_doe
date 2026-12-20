function cal_lp_3d
% Fitting LP file

datapath =  'G:\\zb\others\data\20260511';

lp_filename = 'lp_dwl_5mm_1um_60_f0_0511*';
lp_name = 'lp_dwl_5mm_1um_60_f0_0511.mat';
dep_name = 'gt0511-70-110s.mat';

lp_filepath = 'G:\\zb\others\fitdata\lp_depth\';
lp_fitpath = 'G:\\zb\others\fitdata\lp_fit_files\';
gt_filepath = 'G:\\zb\others\fitdata\gt_fit_files\';

amp0 = 0.25;
% amp0 = 0.5;
lp_file = dir(fullfile(datapath,lp_filename));
lp_filename = lp_file(1).name;

addpath('function_analysis\')
gt_file = dir(fullfile(gt_filepath,dep_name));
gt_file = fullfile(gt_file.folder,gt_file.name);
load(gt_file,"gt_model")

% Column clip
PeakProm = [0.005,0.02,0.03,0.06,0.08,...
            0.3,0.3,0.3,0.3,0.3,0.3];
period_list = [2,3,4,5,6,    8,10,16,60,100,200]; % LP图案 in um
% period_list = [2,3,4,5,    6,7,    8,10,16,60]; % LP图案 in um
num_col = length(period_list);
f0 = 1./period_list;
f_max = 1/min(period_list);

% load data
fid = fopen(fullfile(datapath,lp_filename), 'r');
% 读取前18行，提取关键参数
for i = 1:18
    line = fgetl(fid);
    if contains(line, 'X resolution (Xcv)')
        dx = str2double(extractAfter(line, '='))
    elseif contains(line, 'Y resolution (Ycv)')
        dy = str2double(extractAfter(line, '='))
    end
end
% 关闭文件
fclose(fid);
% 从第19行开始读取高度分布数据，跳过表头行
data = readmatrix(fullfile(datapath,lp_filename), 'NumHeaderLines', 19);
% 将读取的数据存储到Z矩阵中
Z0 = -data(:,2:end);
% 鼠标选择两点以划线
figure;
imagesc(Z0); 
title('Draw line')
h = imline(gca); position = wait(h); close
x_put = position(:,1); y_put = position(:,2);
numPoints = round(1.1*max(size(Z0))); % 可以调整点的数量
z0 = improfile(Z0, x_put, y_put, numPoints)';
x0 = sqrt((dx*linspace(x_put(1),x_put(2),numPoints)).^2 +...
              (dy*linspace(y_put(1),y_put(2),numPoints)).^2);

figure('Position',[0,100,1000,400])
plot(z0)
title('输入最前的参考零位置')
[zero_pos1,~] = ginput(1);
title('输入最后的参考零位置')
[zero_pos2,~] = ginput(1);
close(gcf)
% detrend
trend = (1:length(z0))/(zero_pos1-zero_pos2) * (z0(round(zero_pos1))-z0(round(zero_pos2))) + z0(round(zero_pos2));
z0 = z0 - trend;
z0 = z0 - z0(round(zero_pos1));

% find peak
[amp_raw,pk_ind]=get_amp(x0,z0,num_col,PeakProm);
% apply GT^{-1}
amp_gt = adjust_amp(x0,z0,gt_model,pk_ind);
% get LP curve
[mod_list,lp_list] = get_lp(amp_gt,amp0);

mod = mod_list;
save([lp_filepath,lp_name],'f0',"mod");

% save lp & lp_fit
% fit LP model
load([lp_filepath,lp_name],'f0',"mod")
% normalize
mod_list = mod/max(mod);
lp_list = 1./mod_list;
f_max = f0(1);
% f_max = 0.5;
figure
% Define the list of options for the drop-down menu
options = {'exp2','exp1', 'power1', 'power2','poly2','poly3','poly5'};
c = uicontrol('Style', 'popupmenu', 'String', options, ...
    'Position', [20 50 100 20], 'Callback', @selectOption);
    function selectOption(src,event)
        val = c.Value;
        str = c.String;
        ftype = fittype(str{val});
        mtf_fit = fit(f0(:),1./lp_list',ftype);
        f2 = linspace(1e-3,f_max,50);
        a2 = mtf_fit(f2);
        yyaxis("left")
        plot(f0,mod_list,'*')
        hold on
        yyaxis("left")
        plot(f2,a2,'--')
        xlabel('Spatial Freq. / um^{-1}')
        ylabel('MTF')
        a2 = 1./mtf_fit(f2);
        hold off

        yyaxis("right")
        semilogy(f0,lp_list,'*')
        hold on
        semilogy(f2,a2,'--')
        xlabel('Spatial Freq. / um^{-1}')
        ylabel('LP factor')
        hold off

        % save model array
        names = coeffnames(mtf_fit);
        lp_model.mtf_coeff = zeros(1,length(names));
        for ii = 1:length(names)
            lp_model.mtf_coeff(ii) = eval(['mtf_fit.' names{ii}]);
        end
        lp_model.mtf_fit = mtf_fit;
        lp_model.f_max = f_max;
        lp_model.fit_type = str{val};
        lp_model

        mod = mod_list;
        % save([lp_filepath,lp_name],'f0',"mod");
        save([lp_fitpath,lp_name],'lp_model');
        disp(['Saved: ' lp_name])
    end

end

